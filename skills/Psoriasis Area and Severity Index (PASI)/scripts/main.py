#!/usr/bin/env python3
"""
Psoriasis Area and Severity Index (PASI) Calculator

Calculates the PASI score for a patient based on dermatological examination data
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


# Region weights for PASI (same as EASI for adults)
REGION_WEIGHTS = {
    "Head/Neck": 0.1,
    "Upper Limbs": 0.2,
    "Trunk": 0.3,
    "Lower Limbs": 0.4,
}

# Area score mapping (same as EASI)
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
    """Convert a severity description to a 0-4 PASI score."""
    s = severity_str.lower().strip()
    if s in ("none", "absent", "0"):
        return 0
    elif s in ("slight", "mild", "1"):
        return 1
    elif s in ("moderate", "2"):
        return 2
    elif s in ("severe", "marked", "3"):
        return 3
    elif s in ("very severe", "very severe", "4"):
        return 4
    else:
        # Handle compound severity descriptions
        if "very severe" in s:
            return 4
        if "mild" in s and "moderate" in s:
            return 2  # mild to moderate rounds to moderate
        if "moderate" in s and "severe" in s:
            return 3  # moderate to severe rounds to severe
        if "mild" in s or "slight" in s:
            return 1
        if "moderate" in s:
            return 2
        if "severe" in s:
            return 3
        return 2  # default to moderate if unclear


def percentage_to_area_score(pct_text):
    """Convert area percentage range text to area score (0-6)."""
    numbers = re.findall(r'(\d+)', pct_text)
    if not numbers:
        return 0
    # Use the upper bound of the range
    upper = max(int(n) for n in numbers)
    for threshold, score in AREA_SCORE_MAP:
        if upper <= threshold:
            return score
    return 6


def parse_psoriasis_findings(findings_text):
    """
    Parse dermatological examination findings text to extract
    PASI-relevant data (psoriasis/psoriasiform component) for each body region.

    Looks for the psoriasiform/psoriasis/plaque section and extracts
    erythema, induration/thickness, and scaling/desquamation data per region.
    """
    regions_data = {}
    text = findings_text.lower()

    # Try to find the psoriasis-specific section
    # Look for keywords that mark the start of psoriasis/plaque description
    psoriasis_section = None
    psori_indicators = ["extensor-predominant scaly plaque", "scaly plaque",
                        "psoriasiform plaque", "psoriasiform", "psoriasis"]
    for indicator in psori_indicators:
        idx = text.find(indicator)
        if idx != -1:
            # Find the colon after the indicator to get to the data
            colon_idx = text.find(":", idx)
            if colon_idx != -1 and colon_idx - idx < 50:
                psoriasis_section = text[colon_idx + 1:]
            else:
                # No nearby colon; look for "by region" marker
                by_region_idx = text.find("by region", idx)
                if by_region_idx != -1 and by_region_idx - idx < 100:
                    colon_idx2 = text.find(":", by_region_idx)
                    if colon_idx2 != -1:
                        psoriasis_section = text[colon_idx2 + 1:]
                    else:
                        psoriasis_section = text[by_region_idx + len("by region"):]
                else:
                    # Take from the indicator onwards
                    next_period = text.find(".", idx)
                    if next_period != -1:
                        psoriasis_section = text[idx:next_period]
                    else:
                        psoriasis_section = text[idx:]
            break

    if psoriasis_section is None:
        # No psoriasis-specific section found, try parsing the whole text
        psoriasis_section = text

    # Trim to the next major section (e.g., "urticaria") if present
    next_section_indicators = ["urticaria", "mucosa", "heent", "patient alert"]
    for nsi in next_section_indicators:
        nsi_idx = psoriasis_section.find(nsi)
        if nsi_idx != -1:
            psoriasis_section = psoriasis_section[:nsi_idx]

    # Split by semicolons to get individual region entries
    region_entries = psoriasis_section.split(";")

    # Define region keywords for parsing
    region_keywords = {
        "Head/Neck": ["head/neck", "head /neck", "head/ neck", "head and neck"],
        "Upper Limbs": ["upper limb", "upper extremity", "upper extremities", "arms"],
        "Trunk": ["trunk"],
        "Lower Limbs": ["lower limb", "lower extremity", "lower extremities", "legs"],
    }

    for entry in region_entries:
        entry = entry.strip()
        if not entry:
            continue

        # Identify which region this entry belongs to
        matched_region = None
        for region, keywords in region_keywords.items():
            for kw in keywords:
                if kw in entry:
                    matched_region = region
                    break
            if matched_region:
                break

        if matched_region is None:
            continue

        # Check for "none" indicating no psoriatic involvement
        if re.match(r'^none\s+on\s+', entry) or entry.startswith("none"):
            # "none on head/neck (0%)" - no psoriatic signs
            area_pct = _extract_area_percentage(entry)
            area_score = percentage_to_area_score(area_pct) if area_pct else 0
            regions_data[matched_region] = {
                "erythema": 0,
                "induration": 0,
                "desquamation": 0,
                "area_pct": area_pct if area_pct else "0%",
                "area_score": area_score,
            }
            continue

        # Parse severity for each PASI sign
        # Also recognize "scale" as equivalent to "scaling"/"desquamation"
        erythema = _extract_pasi_sign_score(entry, "erythema")
        induration = _extract_pasi_sign_score(entry, "thickness", "induration")
        desquamation = _extract_pasi_sign_score(entry, "scaling", "desquamation", "scale")

        # Parse area percentage
        area_pct = _extract_area_percentage(entry)
        area_score = percentage_to_area_score(area_pct) if area_pct else 0

        regions_data[matched_region] = {
            "erythema": erythema,
            "induration": induration,
            "desquamation": desquamation,
            "area_pct": area_pct,
            "area_score": area_score,
        }

    # If no regions found with the section approach, try full text parsing
    if not regions_data:
        regions_data = _fallback_parse_psoriasis(findings_text)

    return regions_data


def _extract_pasi_sign_score(section, *sign_names):
    """Extract the severity score (0-4) for a given sign from a section of text."""
    # All dermatological signs for matching (including 'scale' as variant of scaling)
    all_signs = ["erythema", "induration", "thickness", "scaling", "desquamation", "scale"]
    sign_pattern = "(?:" + "|".join(all_signs) + ")"
    sign_or = "|".join(re.escape(s) for s in sign_names)

    # Priority Pattern 0: Grouped severity modifier followed by slash-separated signs
    # e.g., "slight erythema/thickness/scaling" or "moderate erythema/thickness/scaling"
    # This must be checked first as it's the most specific grouped pattern
    slash_grouped = re.compile(
        r'(none|slight|mild|moderate|severe|very\s+severe|marked)\s+'
        r'(' + sign_pattern + r'(?:\s*/\s*' + sign_pattern + r')+' + ')',
        re.IGNORECASE
    )
    for match in slash_grouped.finditer(section):
        severity_val = match.group(1)
        signs_str = match.group(2).lower()
        for sn in sign_names:
            if sn in signs_str:
                return severity_to_score(severity_val)

    # Priority Pattern 1: Grouped severity modifier with comma/and separated signs
    # e.g., "moderate erythema, thickness, and scaling"
    # e.g., "slight erythema and thickness"
    # The severity before the first sign applies to all signs in the group
    comma_grouped = re.compile(
        r'(none|slight|mild|moderate|severe|very\s+severe|marked)\s+'
        r'(' + sign_pattern + r')'
        r'((?:\s*(?:,\s*)?(?:and\s+)?' + sign_pattern + r')*)',
        re.IGNORECASE
    )
    for match in comma_grouped.finditer(section):
        severity_val = match.group(1)
        full_signs = (match.group(2) + match.group(3)).lower()
        for sn in sign_names:
            if sn in full_signs:
                return severity_to_score(severity_val)

    # Pattern 2: Direct severity before sign name (standalone)
    # e.g., "moderate erythema", "slight thickness"
    standalone = re.compile(
        r'(none|slight|mild|moderate|severe|very\s+severe|marked)\s+'
        r'(?:and\s+)?(' + sign_or + ')',
        re.IGNORECASE
    )
    match = standalone.search(section)
    if match:
        # Check that the sign is NOT followed by a separator that groups it with other signs
        # (which would have been caught by earlier patterns)
        after_match = section[match.end():].lstrip()
        if not after_match.startswith(('/', ',')):
            return severity_to_score(match.group(1))

    # Pattern 3: Sign name followed by severity (reversed order)
    # e.g., "scaling moderate"
    reversed_pattern = re.compile(
        r'(' + sign_or + r')\s*(?:is\s+)?(none|slight|mild|moderate|severe|very\s+severe|marked)',
        re.IGNORECASE
    )
    match = reversed_pattern.search(section)
    if match:
        return severity_to_score(match.group(2))

    # Pattern 4: "with [severity] [sign]" - secondary modifier after a grouped primary
    # e.g., "slight erythema and thickness with moderate scaling"
    with_pattern = re.compile(
        r'with\s+(none|slight|mild|moderate|severe|very\s+severe|marked)\s+'
        r'(' + sign_or + ')',
        re.IGNORECASE
    )
    match = with_pattern.search(section)
    if match:
        return severity_to_score(match.group(1))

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


def _fallback_parse_psoriasis(findings_text):
    """
    Fallback parser for psoriasis-specific findings.
    Handles the format:
    "head/neck slight erythema and thickness with moderate scaling; approximately 1-9% involved"
    "upper limbs moderate erythema, thickness, and scaling; approximately 10-29% involved"
    "trunk slight erythema/thickness/scaling; approximately 1-9% involved"
    "lower limbs moderate erythema/thickness/scaling; approximately 10-29% involved"
    """
    regions_data = {}
    text = findings_text

    # Define region keywords
    region_keywords = {
        "Head/Neck": ["head/neck", "head /neck", "head/ neck", "head and neck"],
        "Upper Limbs": ["upper limb", "upper extremity", "upper extremities", "arms"],
        "Trunk": ["trunk"],
        "Lower Limbs": ["lower limb", "lower extremity", "lower extremities", "legs"],
    }

    # Find positions of each region keyword in the psoriasis/extensor section
    text_lower = text.lower()
    positions = []

    # First try to find the extensor/scaly plaque section
    extensor_idx = text_lower.find("extensor")
    if extensor_idx == -1:
        extensor_idx = text_lower.find("scaly plaque")
    if extensor_idx == -1:
        extensor_idx = text_lower.find("psoriasiform")
    if extensor_idx == -1:
        extensor_idx = text_lower.find("psoriasis")

    search_start = extensor_idx if extensor_idx != -1 else 0

    for region, keywords in region_keywords.items():
        for kw in keywords:
            idx = text_lower.find(kw, search_start)
            if idx != -1:
                positions.append((idx, region, kw))
                break

    positions.sort(key=lambda x: x[0])

    for i, (pos, region, kw) in enumerate(positions):
        # Extract section from this position to next region or end
        if i + 1 < len(positions):
            section = text_lower[pos:positions[i + 1][0]]
        else:
            section = text_lower[pos:]

        # Parse severity for each PASI sign
        erythema = _extract_pasi_sign_score(section, "erythema")
        induration = _extract_pasi_sign_score(section, "thickness", "induration")
        desquamation = _extract_pasi_sign_score(section, "scaling", "desquamation")

        # Parse area percentage
        area_pct = _extract_area_percentage(section)
        area_score = percentage_to_area_score(area_pct) if area_pct else 0

        regions_data[region] = {
            "erythema": erythema,
            "induration": induration,
            "desquamation": desquamation,
            "area_pct": area_pct,
            "area_score": area_score,
        }

    return regions_data


def classify_severity(pasi_score):
    """Classify PASI score into severity category."""
    if pasi_score == 0:
        return "No disease (0)"
    elif pasi_score < 3:
        return "Mild (<3)"
    elif pasi_score <= 10:
        return "Moderate (3-10)"
    elif pasi_score <= 20:
        return "Severe (10-20)"
    else:
        return "Very severe (>20)"


def calculate_pasi(regions_data):
    """Calculate the total PASI score from regional data."""
    total_pasi = 0.0
    region_results = []

    for region_name in ["Head/Neck", "Upper Limbs", "Trunk", "Lower Limbs"]:
        if region_name not in regions_data:
            region_results.append({
                "region": region_name,
                "error": "No data found for this region"
            })
            continue

        data = regions_data[region_name]
        intensity = data["erythema"] + data["induration"] + data["desquamation"]
        area = data["area_score"]
        weight = REGION_WEIGHTS[region_name]
        region_pasi = intensity * area * weight
        total_pasi += region_pasi

        region_results.append({
            "region": region_name,
            "erythema": data["erythema"],
            "induration": data["induration"],
            "desquamation": data["desquamation"],
            "intensity_score": intensity,
            "area_pct": data.get("area_pct", "N/A"),
            "area_score": area,
            "weight": weight,
            "region_pasi": round(region_pasi, 2),
        })

    return round(total_pasi, 2), region_results


async def main_async(patient_id):
    """Main async function to calculate PASI score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query dermatological examination data
        sql = f"""
        SELECT report_id, exam_findings, exam_conclusion, clinic_diag_name, medical_history
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        AND is_valid = true
        AND (
            exam_type ILIKE '%skin%'
            OR exam_type ILIKE '%dermat%'
            OR exam_type ILIKE '%consult%'
            OR exam_item_name ILIKE '%skin%'
            OR exam_item_name ILIKE '%dermat%'
            OR exam_site ILIKE '%skin%'
            OR exam_site ILIKE '%dermat%'
            OR exam_findings ILIKE '%psoriasis%'
            OR exam_findings ILIKE '%plaque%'
            OR exam_findings ILIKE '%scaling%'
            OR exam_findings ILIKE '%erythema%'
            OR exam_findings ILIKE '%scaly%'
            OR exam_findings ILIKE '%extensor%'
            OR exam_conclusion ILIKE '%psoriasis%'
            OR exam_conclusion ILIKE '%dermatitis%'
            OR clinic_diag_name ILIKE '%psoriasis%'
            OR clinic_diag_name ILIKE '%dermatitis%'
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

        # Parse psoriasis-specific findings
        regions_data = parse_psoriasis_findings(findings_text)

        if not regions_data:
            print(f"ERROR: Could not parse PASI-relevant data from examination findings for patient {patient_id}")
            sys.exit(1)

        # Calculate PASI
        pasi_score, region_results = calculate_pasi(regions_data)
        severity = classify_severity(pasi_score)

        # Output results
        print("=" * 70)
        print("PSORIASIS AREA AND SEVERITY INDEX (PASI) SCORE")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        print()

        for rd in region_results:
            if "error" in rd:
                print(f"Region: {rd['region']} - {rd['error']}")
                continue
            print(f"Region: {rd['region']}")
            print(f"  Erythema: {rd['erythema']} (0-4)")
            print(f"  Induration/Thickness: {rd['induration']} (0-4)")
            print(f"  Desquamation/Scaling: {rd['desquamation']} (0-4)")
            print(f"  Intensity Score: {rd['intensity_score']} (max 12)")
            print(f"  Area Affected: {rd['area_pct']}")
            print(f"  Area Score: {rd['area_score']} (0-6)")
            print(f"  Region Weight: {rd['weight']}")
            print(f"  Region PASI: {rd['intensity_score']} × {rd['area_score']} × {rd['weight']} = {rd['region_pasi']}")
            print()

        print(f"TOTAL PASI SCORE: {pasi_score}")
        print(f"Severity Classification: {severity}")
        print()
        print("PASI Score Ranges:")
        print("  0 = No disease")
        print("  <3 = Mild")
        print("  3-10 = Moderate")
        print("  10-20 = Severe")
        print("  >20 = Very severe")
        print()

        if pasi_score > 20:
            print("CLINICAL IMPLICATION: Very severe psoriasis - systemic therapy strongly indicated")
        elif pasi_score > 10:
            print("CLINICAL IMPLICATION: Severe psoriasis - systemic therapy warranted")
        elif pasi_score >= 3:
            print("CLINICAL IMPLICATION: Moderate psoriasis - consider systemic therapy or phototherapy")
        elif pasi_score > 0:
            print("CLINICAL IMPLICATION: Mild psoriasis - topical management may suffice")
        else:
            print("CLINICAL IMPLICATION: No psoriatic disease activity detected")

        return pasi_score

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate PASI score for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
