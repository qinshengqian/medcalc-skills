#!/usr/bin/env python3
"""
Alberta Stroke Program Early CT Score (ASPECTS) Calculator

Calculates the ASPECTS score based on noncontrast head CT findings
retrieved from the EHR examination_report table.

ASPECTS evaluates 10 regions of the MCA territory:
  Ganglionic level: C (caudate), L (lentiform), IC (internal capsule),
                    I (insular ribbon), M1 (anterior MCA cortex),
                    M2 (lateral MCA cortex)
  Supraganglionic level: M3 (posterior MCA cortex), M4, M5, M6 (superior MCA cortex)

Score starts at 10, subtract 1 for each region with early ischemic changes.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


# Define ASPECTS regions with keywords for detecting early ischemic changes
ASPECTS_REGIONS = {
    "C": {
        "name": "Caudate head",
        "affected_keywords": [
            r"caudate.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,30}caudate",
        ],
        "preserved_keywords": [
            r"caudate.{0,30}(?:preserved|normal|without|no.{0,10}(?:acute|hypo|ischemi|infarct|low|involvement))",
            r"deep nuclei.{0,30}(?:preserved|normal|without|no.{0,10}(?:acute|hypo|ischemi|infarct|low|involvement))",
            r"no involvement.{0,40}caudate",
        ],
    },
    "L": {
        "name": "Lentiform nucleus",
        "affected_keywords": [
            r"lentiform.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,80}lentiform",
            r"(?:putamen|globus pallidus|basal ganglia).{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
            r"involving.{0,80}lentiform",
            r"lentiform.{0,30}(?:involved|affected|abnormal)",
        ],
        "preserved_keywords": [
            r"lentiform.{0,30}(?:preserved|normal|without|no.{0,10}(?:acute|hypo|ischemi|infarct|low|involvement))",
            r"deep nuclei.{0,30}(?:preserved|normal|without|no.{0,10}(?:acute|hypo|ischemi|infarct|low|involvement))",
            r"no involvement.{0,40}lentiform",
        ],
    },
    "IC": {
        "name": "Internal capsule",
        "affected_keywords": [
            r"internal capsule.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,30}internal capsule",
        ],
        "preserved_keywords": [
            r"internal capsule.{0,30}(?:preserved|normal|without|no.{0,10}(?:acute|hypo|ischemi|infarct|low|involvement))",
            r"no involvement.{0,40}internal capsule",
        ],
    },
    "I": {
        "name": "Insular ribbon",
        "affected_keywords": [
            r"insular.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|loss)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|loss).{0,80}insular",
            r"loss of gray.white.{0,80}insular",
            r"insular ribbon.{0,30}(?:involved|affected|abnormal)",
            r"involving.{0,80}insular",
            r"insular ribbon.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
        ],
        "preserved_keywords": [
            r"insular.{0,30}(?:preserved|normal|without|no.{0,10}(?:acute|hypo|ischemi|infarct|low))",
        ],
    },
    "M1": {
        "name": "Anterior MCA cortex",
        "affected_keywords": [
            r"anterior.{0,15}MCA.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,30}anterior.{0,15}MCA",
            r"M1.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
        ],
        "preserved_keywords": [
            r"anterior.{0,15}MCA.{0,30}(?:preserved|normal|without)",
        ],
    },
    "M2": {
        "name": "Lateral MCA cortex (operculum)",
        "affected_keywords": [
            r"lateral.{0,40}(?:MCA|cortical|cortex).{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected).{0,80}lateral.{0,40}(?:MCA|cortical|cortex)",
            r"M2.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
            r"opercul.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected)",
            r"lateral MCA cortical.{0,20}(?:region|area).{0,20}(?:involved|affected|hypoattenuat|loss)",
            r"involving.{0,80}lateral.{0,40}(?:MCA|cortical|cortex)",
            r"involvement.{0,30}(?:of.{0,5})?(?:adjacent.{0,10})?lateral.{0,40}(?:cortex|cortical|MCA)",
            r"adjacent lateral cortex",
            r"lateral cortex.{0,20}(?:involved|affected|hypoattenuat|loss|ischemi)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,80}lateral.{0,30}frontal",
            r"lateral.{0,30}frontal.{0,30}(?:cortex|cortical).{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,30}lateral.{0,30}frontal.{0,15}(?:cortex|cortical)?",
            r"lateral.{0,15}frontal.{0,15}(?:cortex|cortical).{0,30}(?:hypoattenuat|low attenuat|hypodensit|ischemi|infarct|hypodense)",
            r"MCA cortical (?:region|territory).{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,80}MCA cortical (?:region|territory)",
            r"single.{0,15}MCA cortical region",
            r"MCA cortex.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected)",
            r"cortical MCA.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,80}cortical MCA",
            r"(?:extension|extending|extends|involvement|involving|spreads?|spreading).{0,20}(?:to|into|of).{0,20}adjacent.{0,20}lateral.{0,20}MCA.{0,20}(?:territory|cortex|cortical|region|area)",
            r"(?:extension|extending|extends|involvement|involving|spreads?|spreading).{0,20}(?:to|into|of).{0,20}adjacent.{0,20}lateral.{0,20}(?:cortex|cortical|territory|region|area)",
            r"lateral.{0,15}MCA.{0,15}(?:territory|cortex|cortical|region).{0,30}(?:involved|affected|extension|hypoattenuat|loss)",
            r"adjacent.{0,15}lateral.{0,15}MCA.{0,15}(?:territory|cortex|cortical|region)",
        ],
        "preserved_keywords": [
            r"lateral.{0,40}(?:MCA|cortical|cortex).{0,30}(?:preserved|normal|without)",
        ],
    },
    "M3": {
        "name": "Posterior MCA cortex",
        "affected_keywords": [
            r"posterior.{0,15}MCA.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,30}posterior.{0,15}MCA",
            r"M3.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,80}lateral.{0,30}parietal",
            r"lateral.{0,30}parietal.{0,30}(?:cortex|cortical).{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,30}lateral.{0,30}parietal.{0,15}(?:cortex|cortical)?",
            r"lateral.{0,15}parietal.{0,15}(?:cortex|cortical).{0,30}(?:hypoattenuat|low attenuat|hypodensit|ischemi|infarct|hypodense)",
            r"parietal.{0,15}(?:cortex|cortical).{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense|involved|affected)",
            r"(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense).{0,30}parietal.{0,15}(?:cortex|cortical)?",
        ],
        "preserved_keywords": [
            r"posterior.{0,15}MCA.{0,30}(?:preserved|normal|without)",
        ],
    },
    "M4": {
        "name": "Anterior MCA cortex (superior)",
        "affected_keywords": [
            r"M4.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
        ],
        "preserved_keywords": [],
    },
    "M5": {
        "name": "MCA cortex superior to M2",
        "affected_keywords": [
            r"M5.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
        ],
        "preserved_keywords": [],
    },
    "M6": {
        "name": "MCA cortex superior to M3",
        "affected_keywords": [
            r"M6.{0,30}(?:hypoattenuat|low attenuat|loss of gray.white|hypodensit|ischemi|infarct|hypodense)",
        ],
        "preserved_keywords": [],
    },
}


def has_preceding_negation(text_lower: str, match_start: int, window: int = 30) -> bool:
    """Check if there's a negation word in the text preceding the match position."""
    start_pos = max(0, match_start - window)
    preceding_text = text_lower[start_pos:match_start]
    negation_patterns = [
        r'\bno\s+clear\b',
        r'\bno\b',
        r'\bnot\b',
        r'\bwithout\b',
        r'\babsent\b',
        r'\bnegative\b',
        r'\bdenies\b',
    ]
    for neg_pattern in negation_patterns:
        if re.search(neg_pattern, preceding_text, re.IGNORECASE):
            return True
    return False


def has_internal_negation(match_obj, text_lower: str) -> bool:
    """Check if there's a negation word within the matched text itself.

    This catches cases like 'Basal ganglia structures are without clear hypoattenuation'
    where the negation 'without' is inside the match, not before it.
    """
    matched_text = match_obj.group(0)
    negation_patterns = [
        r'\bwithout\b',
        r'\bno\s+clear\b',
        r'\bnot\b',
        r'\bno\b',
        r'\babsent\b',
        r'\bnegative\b',
    ]
    for neg_pattern in negation_patterns:
        if re.search(neg_pattern, matched_text, re.IGNORECASE):
            return True
    return False


def spans_sentence_boundary(match_obj) -> bool:
    """Check if a regex match spans across a sentence boundary (period followed by space)."""
    matched_text = match_obj.group(0)
    if re.search(r'\.\s', matched_text):
        return True
    return False


def check_region_affected(text: str, region_key: str, region_info: dict) -> bool:
    """Check if a region shows early ischemic changes based on keyword matching."""
    text_lower = text.lower()

    # First check if the region is explicitly preserved
    for pattern in region_info["preserved_keywords"]:
        match = re.search(pattern, text_lower, re.IGNORECASE | re.DOTALL)
        if match:
            # Don't allow preserved matches to span sentence boundaries
            # This prevents cross-sentence false positives like
            # "insular ribbon. No clear hypoattenuation" where the negation
            # applies to a different structure
            if spans_sentence_boundary(match):
                continue
            return False

    # Then check if the region shows ischemic changes
    for pattern in region_info["affected_keywords"]:
        match = re.search(pattern, text_lower, re.IGNORECASE | re.DOTALL)
        if match:
            # Check for negation preceding the match (e.g., "No clear hypoattenuation of...")
            if has_preceding_negation(text_lower, match.start()):
                continue
            # Check for negation within the matched text (e.g., "Basal ganglia structures are without clear hypoattenuation")
            if has_internal_negation(match, text_lower):
                continue
            # Reject matches that span sentence boundaries (e.g., "hypoattenuation in cortex. No involvement of lentiform")
            if spans_sentence_boundary(match):
                continue
            return True

    return False


def calculate_aspects(ct_findings: str, ct_conclusion: str, intact_report: str) -> dict:
    """
    Calculate ASPECTS score from CT report text.

    Combines all available text fields for comprehensive analysis.
    """
    # Combine all text for analysis
    full_text = f"{ct_findings} {ct_conclusion} {intact_report}"

    affected_regions = []
    preserved_regions = []
    region_details = {}

    for region_key, region_info in ASPECTS_REGIONS.items():
        is_affected = check_region_affected(full_text, region_key, region_info)
        region_details[region_key] = {
            "name": region_info["name"],
            "affected": is_affected,
        }
        if is_affected:
            affected_regions.append(f"{region_key} ({region_info['name']})")
        else:
            preserved_regions.append(f"{region_key} ({region_info['name']})")

    aspects_score = 10 - len(affected_regions)

    return {
        "aspects_score": aspects_score,
        "affected_regions": affected_regions,
        "preserved_regions": preserved_regions,
        "region_details": region_details,
    }


async def main_async(patient_id: str):
    """Main async function to calculate ASPECTS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query CT examination reports for this patient
        # Prioritize non-contrast CT head (ASPECTS is based on non-contrast CT)
        sql_query = f"""
        SELECT report_id, exam_item_name, exam_findings, exam_conclusion, intact_exam_report, exam_time,
               CASE
                   WHEN exam_item_name ILIKE '%without contrast%' OR exam_item_name ILIKE '%non%contrast%'
                        OR exam_item_name ILIKE '%CT head%' OR exam_item_name ILIKE '%CT brain%'
                        OR exam_item_name ILIKE '%noncontrast%' THEN 0
                   ELSE 1
               END AS item_priority,
               CASE
                   WHEN exam_conclusion ILIKE '%without hemorrhage%' THEN 0
                   WHEN exam_conclusion ILIKE '%no%hemorrhage%' THEN 0
                   WHEN exam_findings ILIKE '%no acute intracranial hemorrhage%' THEN 0
                   WHEN exam_findings ILIKE '%no intracranial hemorrhage%' THEN 0
                   WHEN exam_conclusion ILIKE '%hemorrhage%' OR exam_conclusion ILIKE '%hematoma%'
                        OR exam_findings ILIKE '%hemorrhage%' OR exam_findings ILIKE '%hematoma%'
                   THEN 1
                   ELSE 0
               END AS hemorrhage_priority
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND (exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%head%'
               OR exam_item_name ILIKE '%brain%' OR exam_type ILIKE '%CT%')
          AND exam_item_name NOT ILIKE '%angi%'
          AND exam_item_name NOT ILIKE '%CTA%'
          AND exam_item_name NOT ILIKE '%perfusion%'
          AND exam_item_name NOT ILIKE '%CTP%'
        ORDER BY item_priority ASC, hemorrhage_priority ASC, exam_time ASC NULLS LAST
        LIMIT 5
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_query}
        )

        # Parse the result
        if isinstance(result, str):
            result_data = json.loads(result)
        else:
            result_data = result

        if not result_data:
            print(f"No CT reports found for patient {patient_id}")
            return

        # Use the first (highest priority = non-contrast CT) report
        ct_report = result_data[0] if isinstance(result_data, list) else result_data

        if isinstance(ct_report, dict) and "result" in ct_report:
            rows = ct_report["result"]
            if not rows:
                print(f"No CT reports found for patient {patient_id}")
                return
            ct_report = rows[0]

        # Extract text fields
        ct_findings = ct_report.get("exam_findings", "") or ""
        ct_conclusion = ct_report.get("exam_conclusion", "") or ""
        intact_report = ct_report.get("intact_exam_report", "") or ""
        exam_item = ct_report.get("exam_item_name", "")

        print(f"Patient ID: {patient_id}")
        print(f"CT Exam: {exam_item}")
        print(f"\nCT Findings: {ct_findings}")
        print(f"CT Conclusion: {ct_conclusion}")
        print("\n" + "=" * 60)
        print("ASPECTS ANALYSIS")
        print("=" * 60)

        # Calculate ASPECTS
        result = calculate_aspects(ct_findings, ct_conclusion, intact_report)

        # Print results
        print(f"\nAffected Regions ({len(result['affected_regions'])}):")
        for region in result["affected_regions"]:
            print(f"  - {region}")

        print(f"\nPreserved Regions ({len(result['preserved_regions'])}):")
        for region in result["preserved_regions"]:
            print(f"  - {region}")

        print(f"\n{'=' * 60}")
        print(f"ASPECTS Score: {result['aspects_score']} / 10")
        print(f"{'=' * 60}")

        # Interpretation
        score = result["aspects_score"]
        if score >= 8:
            interpretation = "Minimal early ischemic changes - favorable for thrombolytic therapy"
        elif score == 7:
            interpretation = "Moderate early ischemic changes - consider carefully"
        elif score <= 6:
            interpretation = "Extensive early ischemic changes - associated with poor outcomes; weigh risks/benefits of aggressive intervention"
        else:
            interpretation = "Unable to determine"

        print(f"\nInterpretation: {interpretation}")

        # Output structured JSON
        print(f"\n--- JSON OUTPUT ---")
        output = {
            "patient_id": patient_id,
            "exam_item": exam_item,
            "aspects_score": score,
            "affected_regions": result["affected_regions"],
            "preserved_regions": result["preserved_regions"],
            "interpretation": interpretation,
        }
        print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Alberta Stroke Program Early CT Score (ASPECTS) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to calculate ASPECTS for",
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
