#!/usr/bin/env python3
"""
CT Severity Index (CTSI / Balthazar Score) Calculator for Acute Pancreatitis.

Queries the EHR for CT abdomen imaging reports, parses findings to determine
pancreatic inflammation grade and necrosis extent, then calculates the CTSI.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def is_negated(text: str, match_start: int, window: int = 60) -> bool:
    """
    Check if a regex match at position match_start is negated by a negation word
    in the same sentence within a window of characters before the match.
    """
    start = max(0, match_start - window)
    prefix = text[start:match_start].lower()

    # Find the last sentence boundary before the match
    last_period = prefix.rfind('.')
    if last_period >= 0:
        sentence_prefix = prefix[last_period + 1:].strip()
    else:
        sentence_prefix = prefix.strip()

    negation_patterns = [
        r'\bno\b',
        r'\bwithout\b',
        r'\babsent\b',
        r'\bnegative\s+for\b',
        r'\bno\s+evidence\s+of\b',
        r'\bnone\b',
    ]
    for neg in negation_patterns:
        if re.search(neg, sentence_prefix):
            return True
    return False


async def fetch_ct_report(patient_id: str, manager: MCPManager) -> dict:
    """Fetch CT abdomen reports for the given patient from the EHR database."""
    query = (
        "SELECT report_id, exam_type, exam_item_name, exam_findings, exam_conclusion, "
        "enhance_scan_flag, exam_time "
        "FROM examination_report "
        f"WHERE patient_id = '{patient_id}' "
        "AND (exam_type ILIKE '%CT%' OR exam_item_name ILIKE '%CT%' "
        "OR exam_findings ILIKE '%pancrea%' OR exam_conclusion ILIKE '%pancrea%') "
        "ORDER BY exam_time DESC LIMIT 10"
    )
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    # Parse the result - handle various formats from MCP
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    # The result can be a list of {"sql_id": N, "result": [...]} or a dict with "result" key
    rows = None
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
    elif isinstance(data, dict):
        if "result" in data:
            rows = data["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)

    if not rows:
        return None

    # Return the first (most recent) CT report
    return rows[0] if isinstance(rows, list) and len(rows) > 0 else None


def determine_inflammation_grade(findings: str, conclusion: str) -> tuple:
    """
    Determine the Balthazar inflammation grade (A-E) from CT findings text.

    Grade A (0): Normal pancreas
    Grade B (1): Focal/diffuse enlargement, contour irregularity
    Grade C (2): Pancreatic abnormalities + peripancreatic inflammation (stranding)
    Grade D (3): Single peripancreatic fluid collection
    Grade E (4): Two or more fluid collections and/or gas in/adjacent to pancreas
    """
    text = (findings + " " + conclusion).lower()

    # Check for Grade E indicators first (most specific)
    grade_e_patterns = [
        r'multiple\s+(peripancreatic\s+)?fluid\s+collection',
        r'two\s+or\s+more\s+(peripancreatic\s+)?fluid\s+collection',
        r'several\s+(peripancreatic\s+)?fluid\s+collection',
        r'gas\s+in\s+(or\s+adjacent\s+to\s+)?the\s+pancrea',
        r'peripancreatic\s+gas',
        r'fluid\s+collections',  # plural implies multiple
    ]
    for pattern in grade_e_patterns:
        match = re.search(pattern, text)
        if match and not is_negated(text, match.start()):
            return "E", 4

    # Check for Grade D: single fluid collection
    grade_d_patterns = [
        r'a\s+single\s+(peripancreatic\s+)?fluid\s+collection',
        r'one\s+(peripancreatic\s+)?fluid\s+collection',
        r'(?:peripancreatic|pancreatic)\s+fluid\s+collection\b',  # singular
    ]
    plural_match = re.search(r'fluid\s+collections', text)
    has_affirmative_collections = plural_match and not is_negated(text, plural_match.start())
    if not has_affirmative_collections:
        for pattern in grade_d_patterns:
            match = re.search(pattern, text)
            if match and not is_negated(text, match.start()):
                return "D", 3

    # Check for Grade C: peripancreatic inflammation/stranding
    grade_c_patterns = [
        r'peripancreatic\s+inflammat',
        r'peripancreatic\s+stranding',
        r'peripancreatic\s+haziness',
        r'peripancreatic\s+fatty\s+stranding',
        r'peripancreatic\s+fat\s+stranding',
        r'inflammatory\s+stranding',
        r'fat\s+stranding\s+and\s+fluid',
        r'peripancreatic\s+stranding\s+and\s+fluid',
    ]
    for pattern in grade_c_patterns:
        match = re.search(pattern, text)
        if match and not is_negated(text, match.start()):
            return "C", 2

    # Check for Grade B: pancreatic enlargement
    grade_b_patterns = [
        r'pancrea\w+\s+enlargement',
        r'diffuse\s+enlargement\s+of\s+the\s+pancrea',
        r'focal\s+enlargement\s+of\s+the\s+pancrea',
        r'contour\s+irregularity',
    ]
    for pattern in grade_b_patterns:
        match = re.search(pattern, text)
        if match and not is_negated(text, match.start()):
            return "B", 1

    # Default to Grade A if no abnormalities mentioned
    return "A", 0


def determine_necrosis_score(findings: str, conclusion: str) -> tuple:
    """
    Determine the necrosis score from CT findings text.

    No necrosis: 0 points
    ≤30% necrosis: 2 points
    30-50% necrosis: 4 points
    >50% necrosis: 6 points
    """
    text = (findings + " " + conclusion).lower()

    # Check for explicit "0% necrosis" or "necrosis (0%)" patterns first
    zero_necrosis_patterns = [
        r'necrosis\s*\(\s*0\s*%\s*\)',
        r'necrosis\s*\(\s*0\s+percent\s*\)',
        r'0\s*%\s*necrosis',
        r'0\s+percent\s+necrosis',
        r'without\s+(?:pancreatic\s+)?necrosis',
        r'no\s+(?:pancreatic\s+)?necrosis',
        r'no\s+hypoenhancing',
        r'no\s+nonenhancing',
    ]
    for pattern in zero_necrosis_patterns:
        if re.search(pattern, text):
            return "No necrosis", 0

    # Look for necrosis percentage patterns
    # Pattern: "X-Y percent" or "X-Y%"
    percent_range_pattern = r'(\d+)\s*[-–]\s*(\d+)\s*(?:percent|%)'
    match = re.search(percent_range_pattern, text)
    if match:
        if not is_negated(text, match.start()):
            low = int(match.group(1))
            high = int(match.group(2))
            avg = (low + high) / 2.0
            if avg <= 30:
                return "<=30%", 2
            elif avg <= 50:
                return "30-50%", 4
            else:
                return ">50%", 6

    # Pattern: "approximately X percent" or "about X%"
    approx_pattern = r'(?:approximately|about|approx\.|~)\s*(\d+)\s*(?:percent|%)'
    match = re.search(approx_pattern, text)
    if match:
        if not is_negated(text, match.start()):
            val = int(match.group(1))
            if val <= 30:
                return "<=30%", 2
            elif val <= 50:
                return "30-50%", 4
            else:
                return ">50%", 6

    # Pattern: simple "X percent" or "X%" - only in necrosis context
    simple_pattern = r'(\d+)\s*(?:percent|%)'
    for sm in re.finditer(simple_pattern, text):
        context_start = max(0, sm.start() - 50)
        context_end = min(len(text), sm.end() + 50)
        context = text[context_start:context_end]
        if re.search(r'necrosis|necrotic|nonenhanc|parenchymal', context):
            if not is_negated(text, sm.start()):
                val = int(sm.group(1))
                if val == 0:
                    return "No necrosis", 0
                elif val <= 30:
                    return "<=30%", 2
                elif val <= 50:
                    return "30-50%", 4
                else:
                    return ">50%", 6

    # Check for necrosis mentions without percentage
    necrosis_patterns = [r'necrosis', r'necrotic', r'nonenhanc']
    for pattern in necrosis_patterns:
        match = re.search(pattern, text)
        if match:
            if not is_negated(text, match.start()):
                return "<=30% (estimated)", 2

    return "No necrosis", 0


def classify_severity(ctsi_score: int) -> str:
    """Classify severity based on CTSI score."""
    if ctsi_score <= 3:
        return "Mild (CTSI 0-3)"
    elif ctsi_score <= 6:
        return "Moderate (CTSI 4-6)"
    else:
        return "Severe (CTSI 7-10)"


async def calculate_ctsi(patient_id: str) -> dict:
    """Main calculation function for CTSI."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Fetch CT report from EHR
        report = await fetch_ct_report(patient_id, manager)

        if not report:
            return {
                "error": f"No CT abdomen imaging report found for patient {patient_id}",
                "patient_id": patient_id,
                "ctsi_score": None,
                "severity_category": None
            }

        findings = report.get("exam_findings", "") or ""
        conclusion = report.get("exam_conclusion", "") or ""
        exam_item = report.get("exam_item_name", "")
        exam_time = report.get("exam_time", "")
        enhance_flag = report.get("enhance_scan_flag", "")

        # Step 2: Determine inflammation grade
        inflammation_grade, inflammation_score = determine_inflammation_grade(findings, conclusion)

        # Step 3: Determine necrosis score
        necrosis_pct, necrosis_score = determine_necrosis_score(findings, conclusion)

        # Step 4: Calculate CTSI
        ctsi_score = inflammation_score + necrosis_score

        # Step 5: Classify severity
        severity_category = classify_severity(ctsi_score)

        result = {
            "patient_id": patient_id,
            "ct_report": {
                "exam_item_name": exam_item,
                "exam_time": str(exam_time),
                "contrast_enhanced": enhance_flag.strip().lower() in ("y", "yes", "true", "1"),
                "key_findings": findings[:300] + "..." if len(findings) > 300 else findings,
                "conclusion": conclusion[:300] + "..." if len(conclusion) > 300 else conclusion,
            },
            "inflammation_grade": inflammation_grade,
            "inflammation_score": inflammation_score,
            "necrosis_percentage": necrosis_pct,
            "necrosis_score": necrosis_score,
            "ctsi_score": ctsi_score,
            "severity_category": severity_category,
            "interpretation": {
                "0-3": "Mild disease - low morbidity/mortality",
                "4-6": "Moderate disease - intermediate complication risk",
                "7-10": "Severe disease - high morbidity (~17% mortality), likely ICU needed"
            }
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate CT Severity Index (Balthazar Score) for Acute Pancreatitis"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to calculate CTSI for"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_ctsi(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
