#!/usr/bin/env python3
"""
Eczema Area and Severity Index (EASI) Calculator

Calculates the EASI score for a patient based on dermatological examination data
retrieved from the EHR database.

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


# Region weights for adults (age >= 8)
REGION_WEIGHTS = {
    "Head/Neck": 0.1,
    "Upper Limbs": 0.2,
    "Trunk": 0.3,
    "Lower Limbs": 0.4,
}

# Area score mapping
AREA_SCORE_MAP = [
    (0, 0),       # 0%
    (9, 1),       # 1-9%
    (29, 2),      # 10-29%
    (49, 3),      # 30-49%
    (69, 4),      # 50-69%
    (89, 5),      # 70-89%
    (100, 6),     # 90-100%
]


def severity_to_score(severity_str):
    """Convert a severity description to a 0-3 score."""
    s = severity_str.lower().strip()
    if s in ("none", "absent", "0"):
        return 0
    elif s in ("mild", "slight", "1"):
        return 1
    elif s in ("moderate", "2"):
        return 2
    elif s in ("severe", "marked", "3"):
        return 3
    else:
        # Default moderate for ambiguous terms
        if "mild" in s and "moderate" in s:
            return 2  # mild to moderate rounds up
        if "moderate" in s and "severe" in s:
            return 3  # moderate to severe rounds up
        return 2  # default to moderate if unclear


def percentage_to_area_score(pct_text):
    """Convert area percentage range text to area score (0-6)."""
    # Try to extract percentage numbers
    numbers = re.findall(r'(\d+)', pct_text)
    if not numbers:
        return 0
    # Use the upper bound of the range
    upper = max(int(n) for n in numbers)
    for threshold, score in AREA_SCORE_MAP:
        if upper <= threshold:
            return score
    return 6


def parse_exam_findings(findings_text):
    """
    Parse dermatological examination findings text to extract
    EASI-related data for each body region.

    Expected structure in exam_findings:
    - Head/neck: erythema, induration, excoriations, lichenification, area%
    - Upper limbs: erythema, induration, excoriations, lichenification, area%
    - Trunk: erythema, induration, excoriations, lichenification, area%
    - Lower limbs: erythema, induration, excoriations, lichenification, area%
    """
    regions_data = {}
    text = findings_text.lower()

    # Define parsing patterns for each region
    region_patterns = {
        "Head/Neck": [
            r'head/?neck[^.]*?erythema[^,]*?,\s*([^,]+)\s*induration[^,]*?,\s*([^,]+)\s*excoriation[^,]*?,\s*([^,]+)\s*lichenification[^;]*?(?:approximately|about)\s*([\d\-]+%?\s*\d*%?)',
        ],
        "Upper Limbs": [
            r'upper limbs?[^.]*?erythema[^,]*?,\s*([^,]+)\s*induration[^,]*?,\s*([^,]+)\s*excoriation[^,]*?,\s*([^,]+)\s*lichenification[^;]*?(?:approximately|about)\s*([\d\-]+%?\s*\d*%?)',
        ],
        "Trunk": [
            r'trunk[^.]*?erythema[^,]*?,\s*([^,]*?)\s*induration[^/]*?/[^,]*?lichenification[^;]*?(?:approximately|about)\s*([\d\-]+%?\s*\d*%?)',
            r'trunk[^.]*?erythema[^,]*?,\s*([^,]+)\s*excoriation[^,]*?,\s*([^,]+)\s*induration[^/]*?/[^,]*?lichenification[^;]*?(?:approximately|about)\s*([\d\-]+%?\s*\d*%?)',
        ],
        "Lower Limbs": [
            r'lower limbs?[^.]*?erythema[^,]*?,\s*([^,]+)\s*induration[^,]*?,\s*([^,]+)\s*excoriation[^,]*?,\s*([^,]+)\s*lichenification[^;]*?(?:approximately|about)\s*([\d\-]+%?\s*\d*%?)',
        ],
    }

    # For this implementation, we parse the structured exam findings
    # that follow the pattern observed in the database

    # Head/Neck
    head_match = re.search(
        r'head/?neck[^.]*?'
        r'(?:(?:moderate|severe|mild|slight)\s+)?erythema[^,]*,\s*'
        r'(?:(?:moderate|severe|mild|slight)\s+)?induration[^,]*,\s*'
        r'(?:(?:moderate|severe|mild|slight)\s+)?excoriation[^,]*,\s*'
        r'(?:(?:moderate|severe|mild|slight)\s+)?lichenification[^;]*?'
        r'(?:approximately|about)\s*([\d]+\s*[-–]\s*[\d]+)%',
        text
    )

    # More robust parsing: extract structured data per region
    # Based on the observed format in the database:
    # "head/neck with moderate erythema, moderate induration, moderate excoriations, mild lichenification; approximately 10-29% of region involved"

    region_section_pattern = re.compile(
        r'(head/?neck|upper limbs?|trunk|lower limbs?)'
        r'(?:.*?flexural.*?|.*?with\s+)'
        r'(?:(?:moderate|severe|mild|slight)\s+)?erythema[^,]*,\s*'
        r'(?:(?:moderate|severe|mild|slight)\s+)?(?:induration|papulation)[^,]*,\s*'
        r'(?:(?:moderate|severe|mild|slight)\s+)?excoriation[^,]*,\s*'
        r'(?:(?:moderate|severe|mild|slight)\s+)?lichenification[^;]*?'
        r'(?:approximately|about|~)\s*([\d]+\s*[-–]\s*[\d]+)%',
        re.IGNORECASE
    )

    for match in region_section_pattern.finditer(text):
        region_raw = match.group(1).lower().replace("/", "/").strip()
        if "head" in region_raw or "neck" in region_raw:
            region = "Head/Neck"
        elif "upper" in region_raw:
            region = "Upper Limbs"
        elif "trunk" in region_raw:
            region = "Trunk"
        elif "lower" in region_raw:
            region = "Lower Limbs"
        else:
            continue

        section_text = match.group(0)
        area_pct = match.group(2)

        # Extract severity for each sign
        erythema = 0
        induration = 0
        excoriation = 0
        lichenification = 0

        # Parse each sign's severity from the section
        for sign_name, score_ref in [("erythema", "erythema"), ("induration", "induration"),
                                      ("excoriation", "excoriation"), ("lichenification", "lichenification")]:
            sign_pattern = re.search(
                r'(none|slight|mild|moderate|severe|marked)\s+' + sign_name,
                section_text
            )
            if sign_pattern:
                val = severity_to_score(sign_pattern.group(1))
            else:
                # Try reverse pattern: "moderate erythema"
                sign_pattern2 = re.search(
                    sign_name + r'[^,;]*?(none|slight|mild|moderate|severe|marked)',
                    section_text
                )
                if sign_pattern2:
                    val = severity_to_score(sign_pattern2.group(1))
                else:
                    val = 2  # default moderate

            if sign_name == "erythema":
                erythema = val
            elif sign_name == "induration":
                induration = val
            elif sign_name == "excoriation":
                excoriation = val
            elif sign_name == "lichenification":
                lichenification = val

        area_score = percentage_to_area_score(area_pct)

        regions_data[region] = {
            "erythema": erythema,
            "induration": induration,
            "excoriation": excoriation,
            "lichenification": lichenification,
            "area_pct": area_pct.strip(),
            "area_score": area_score,
        }

    # If regex parsing didn't capture all regions, try the structured
    # keyword-based approach for the specific exam format observed
    if len(regions_data) < 4:
        regions_data = _fallback_parse(findings_text)

    return regions_data


def _fallback_parse(findings_text):
    """
    Fallback parser for the specific structured format:
    "head/neck with moderate erythema, moderate induration, moderate excoriations, mild lichenification; approximately 10-29%"
    "upper limbs with moderate erythema and induration and excoriations, severe lichenification; approximately 50-69%"
    "trunk with moderate erythema and excoriations, mild to moderate induration/lichenification; approximately 30-49%"
    "lower limbs with moderate erythema and induration and excoriations, severe lichenification; approximately 30-49%"
    """
    regions_data = {}
    text = findings_text

    # Map region keywords
    region_keywords = {
        "Head/Neck": ["head/neck", "head /neck", "head/ neck", "head and neck"],
        "Upper Limbs": ["upper limb", "upper extremity", "upper extremities", "arms"],
        "Trunk": ["trunk"],
        "Lower Limbs": ["lower limb", "lower extremity", "lower extremities", "legs"],
    }

    # Split by region keywords
    # Find positions of each region keyword
    positions = []
    for region, keywords in region_keywords.items():
        for kw in keywords:
            idx = text.lower().find(kw)
            if idx != -1:
                positions.append((idx, region, kw))
                break

    positions.sort(key=lambda x: x[0])

    for i, (pos, region, kw) in enumerate(positions):
        # Extract section from this position to next region or end
        if i + 1 < len(positions):
            section = text[pos:positions[i + 1][0]]
        else:
            section = text[pos:]

        section_lower = section.lower()

        # Parse severity for each sign
        erythema = _extract_sign_score(section_lower, "erythema")
        induration = _extract_sign_score(section_lower, "induration")
        excoriation = _extract_sign_score(section_lower, "excoriation")
        lichenification = _extract_sign_score(section_lower, "lichenification")

        # Parse area percentage
        area_pct = _extract_area_percentage(section_lower)
        area_score = percentage_to_area_score(area_pct) if area_pct else 0

        regions_data[region] = {
            "erythema": erythema,
            "induration": induration,
            "excoriation": excoriation,
            "lichenification": lichenification,
            "area_pct": area_pct,
            "area_score": area_score,
        }

    return regions_data


def _extract_sign_score(section, sign_name):
    """Extract the severity score for a given sign from a section of text."""
    sign_name_plural = sign_name + "s"  # e.g., excoriation -> excoriations

    # Pattern 0: Slash-separated signs sharing severity
    # e.g., "mild to moderate induration/lichenification"
    slash_pattern = re.compile(
        r'(mild\s+to\s+moderate|moderate\s+to\s+severe|none|slight|mild|moderate|severe|marked)\s+'
        r'(?:(?:erythema|induration|papulation|excoriation|excoriations|lichenification)(?:/|\s*/\s*))*'
        r'(?:erythema|induration|papulation|excoriation|excoriations|lichenification)',
        re.IGNORECASE
    )
    for match in slash_pattern.finditer(section):
        severity_val = match.group(1)
        signs_str = match.group(0).lower()
        if sign_name in signs_str or sign_name_plural in signs_str:
            return severity_to_score(severity_val)

    # Pattern 1: "moderate erythema", "severe lichenification", "mild to moderate induration"
    # Direct severity before sign name
    patterns = [
        re.compile(r'(mild\s+to\s+moderate|moderate\s+to\s+severe|none|slight|mild|moderate|severe|marked)\s+(?:and\s+)?' + sign_name, re.IGNORECASE),
        re.compile(r'(mild\s+to\s+moderate|moderate\s+to\s+severe|none|slight|mild|moderate|severe|marked)\s+(?:and\s+)?' + sign_name_plural, re.IGNORECASE),
        re.compile(sign_name + r'[^,.;]*?(mild\s+to\s+moderate|moderate\s+to\s+severe|none|slight|mild|moderate|severe|marked)', re.IGNORECASE),
    ]
    for pattern in patterns:
        match = pattern.search(section)
        if match:
            return severity_to_score(match.group(1))

    # Pattern 2: Grouped format like "moderate erythema and induration and excoriations"
    # A severity modifier before the first sign applies to all subsequent signs joined by "and"
    grouped_pattern = re.compile(
        r'(mild\s+to\s+moderate|moderate\s+to\s+severe|none|slight|mild|moderate|severe|marked)\s+'
        r'(?:erythema|induration|papulation|excoriation|excoriations|lichenification)'
        r'(?:\s+and\s+(?:erythema|induration|papulation|excoriation|excoriations|lichenification))*'
        r'(?:\s+and\s+' + sign_name + r')',
        re.IGNORECASE
    )
    match = grouped_pattern.search(section)
    if match:
        return severity_to_score(match.group(1))

    # Pattern 3: Sign appears in a list after a severity modifier
    # e.g., "moderate erythema and induration and excoriations"
    sign_in_group = re.compile(
        r'(mild\s+to\s+moderate|moderate\s+to\s+severe|none|slight|mild|moderate|severe|marked)\s+'
        r'((?:(?:erythema|induration|papulation|excoriation|excoriations|lichenification)\s*(?:\s+and\s+)?)+)',
        re.IGNORECASE
    )
    for match in sign_in_group.finditer(section):
        severity_val = match.group(1)
        signs_str = match.group(2).lower()
        if sign_name in signs_str or sign_name_plural in signs_str or (sign_name == "excoriation" and "excoriations" in signs_str):
            return severity_to_score(severity_val)

    return 0


def _extract_area_percentage(section):
    """Extract area percentage range from text."""
    match = re.search(r'(?:approximately|about|~)\s*([\d]+\s*[-–]\s*[\d]+)%', section)
    if match:
        return match.group(1).replace(" ", "").replace("–", "-")
    # Also try "X%"
    match2 = re.search(r'(\d+)%', section)
    if match2:
        return match2.group(1) + "%"
    return ""


def classify_severity(easi_score):
    """Classify EASI score into severity category."""
    if easi_score == 0:
        return "Clear (0)"
    elif easi_score <= 1.0:
        return "Almost clear (0.1-1.0)"
    elif easi_score <= 3.0:
        return "Mild (1.1-3.0)"
    elif easi_score <= 6.0:
        return "Moderate (3.1-6.0)"
    elif easi_score <= 22.9:
        return "Severe (6.1-22.9)"
    else:
        return "Very severe (23.0-72.0)"


def calculate_easi(regions_data):
    """Calculate the total EASI score from regional data."""
    total_easi = 0.0
    region_results = []

    for region_name in ["Head/Neck", "Upper Limbs", "Trunk", "Lower Limbs"]:
        if region_name not in regions_data:
            region_results.append({
                "region": region_name,
                "error": "No data found for this region"
            })
            continue

        data = regions_data[region_name]
        intensity = data["erythema"] + data["induration"] + data["excoriation"] + data["lichenification"]
        area = data["area_score"]
        weight = REGION_WEIGHTS[region_name]
        region_easi = intensity * area * weight
        total_easi += region_easi

        region_results.append({
            "region": region_name,
            "erythema": data["erythema"],
            "induration": data["induration"],
            "excoriation": data["excoriation"],
            "lichenification": data["lichenification"],
            "intensity_score": intensity,
            "area_pct": data.get("area_pct", "N/A"),
            "area_score": area,
            "weight": weight,
            "region_easi": round(region_easi, 1),
        })

    return round(total_easi, 1), region_results


async def main_async(patient_id):
    """Main async function to calculate EASI score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query dermatological examination data - broad search
        sql = f"""
        SELECT report_id, exam_findings, exam_conclusion, clinic_diag_name, medical_history
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        AND (
            exam_type ILIKE '%skin%'
            OR exam_type ILIKE '%dermat%'
            OR exam_type ILIKE '%consult%'
            OR exam_item_name ILIKE '%skin%'
            OR exam_item_name ILIKE '%dermat%'
            OR exam_site ILIKE '%skin%'
            OR exam_site ILIKE '%dermat%'
            OR exam_findings ILIKE '%eczema%'
            OR exam_findings ILIKE '%dermatitis%'
            OR exam_findings ILIKE '%erythema%'
            OR exam_findings ILIKE '%lichenification%'
            OR exam_findings ILIKE '%excoriation%'
            OR exam_conclusion ILIKE '%eczema%'
            OR exam_conclusion ILIKE '%dermatitis%'
            OR clinic_diag_name ILIKE '%dermatitis%'
            OR clinic_diag_name ILIKE '%eczema%'
        )
        ORDER BY exam_time DESC
        LIMIT 5
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql}
        )

        # Parse the SQL result
        # MCP returns a JSON string like: [{"sql_id": 0, "result": [{...row data...}]}]
        if isinstance(result, str):
            try:
                result_data = json.loads(result)
            except json.JSONDecodeError:
                result_data = result
        else:
            result_data = result

        # Extract exam findings from the nested structure
        findings_text = ""
        rows = []
        if isinstance(result_data, list) and len(result_data) > 0:
            for item in result_data:
                if isinstance(item, dict) and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, list):
                        rows.extend(inner)
                    elif isinstance(inner, str):
                        try:
                            inner_parsed = json.loads(inner)
                            if isinstance(inner_parsed, list):
                                rows.extend(inner_parsed)
                            elif isinstance(inner_parsed, dict):
                                rows.append(inner_parsed)
                        except json.JSONDecodeError:
                            pass
                elif isinstance(item, dict) and item.get("exam_findings"):
                    rows.append(item)
        elif isinstance(result_data, dict):
            if "result" in result_data:
                inner = result_data["result"]
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, str):
                    try:
                        inner_parsed = json.loads(inner)
                        if isinstance(inner_parsed, list):
                            rows.extend(inner_parsed)
                        elif isinstance(inner_parsed, dict):
                            rows.append(inner_parsed)
                    except json.JSONDecodeError:
                        pass
            elif result_data.get("exam_findings"):
                rows.append(result_data)

        for row in rows:
            if isinstance(row, dict) and row.get("exam_findings"):
                findings_text = row["exam_findings"]
                break

        if not findings_text:
            print(f"ERROR: No dermatological examination findings found for patient {patient_id}")
            sys.exit(1)

        # Parse exam findings
        regions_data = parse_exam_findings(findings_text)

        if not regions_data:
            print(f"ERROR: Could not parse EASI-relevant data from examination findings for patient {patient_id}")
            sys.exit(1)

        # Calculate EASI
        easi_score, region_results = calculate_easi(regions_data)
        severity = classify_severity(easi_score)

        # Output results
        print("=" * 70)
        print("ECZEMA AREA AND SEVERITY INDEX (EASI) SCORE")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        print()

        for rd in region_results:
            if "error" in rd:
                print(f"Region: {rd['region']} - {rd['error']}")
                continue
            print(f"Region: {rd['region']}")
            print(f"  Erythema: {rd['erythema']} (0-3)")
            print(f"  Induration/Papulation: {rd['induration']} (0-3)")
            print(f"  Excoriation: {rd['excoriation']} (0-3)")
            print(f"  Lichenification: {rd['lichenification']} (0-3)")
            print(f"  Intensity Score: {rd['intensity_score']} (max 12)")
            print(f"  Area Affected: {rd['area_pct']}")
            print(f"  Area Score: {rd['area_score']} (0-6)")
            print(f"  Region Weight: {rd['weight']}")
            print(f"  Region EASI: {rd['intensity_score']} × {rd['area_score']} × {rd['weight']} = {rd['region_easi']}")
            print()

        print(f"TOTAL EASI SCORE: {easi_score}")
        print(f"Severity Classification: {severity}")
        print()
        print("EASI Score Ranges:")
        print("  0 = Clear")
        print("  0.1-1.0 = Almost clear")
        print("  1.1-3.0 = Mild")
        print("  3.1-6.0 = Moderate")
        print("  6.1-22.9 = Severe")
        print("  23.0-72.0 = Very severe")
        print()

        if easi_score >= 23.0:
            print("CLINICAL IMPLICATION: Very severe atopic dermatitis - systemic therapy warranted")
        elif easi_score >= 6.1:
            print("CLINICAL IMPLICATION: Severe atopic dermatitis - consider systemic therapy")
        elif easi_score >= 3.1:
            print("CLINICAL IMPLICATION: Moderate atopic dermatitis - topical + phototherapy consideration")
        else:
            print("CLINICAL IMPLICATION: Mild atopic dermatitis - topical management may suffice")

        return easi_score

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate EASI score for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
