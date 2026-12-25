#!/usr/bin/env python3
"""
Rule of Nines Calculator
Estimates Total Body Surface Area (TBSA) burned using the Rule of Nines method.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# Keyword-based mapping for parsing clinical text
# (list_of_keyword_patterns, region_display_name, tbsa_value, parent_group)
# parent_group is used to deduplicate: if a broader region in the same group is already matched,
# sub-regions won't be double-counted.
REGION_KEYWORDS = [
    # Broad regions (highest priority - checked first)
    ([r"anterior\s+torso", r"anterior\s+chest\s+and\s+abdomen", r"chest\s+and\s+abdomen"], "Anterior torso (chest + abdomen)", 18, "anterior_torso"),
    ([r"posterior\s+torso", r"posterior\s+trunk", r"entire\s+back"], "Posterior torso (back)", 18, "posterior_torso"),
    ([r"right\s+upper\s+extremity", r"\bright\s+arm\b"], "Right upper extremity", 9, "right_upper"),
    ([r"left\s+upper\s+extremity", r"\bleft\s+arm\b"], "Left upper extremity", 9, "left_upper"),
    ([r"right\s+lower\s+extremity", r"\bright\s+leg\b"], "Right lower extremity", 18, "right_lower"),
    ([r"left\s+lower\s+extremity", r"\bleft\s+leg\b"], "Left lower extremity", 18, "left_lower"),
    ([r"face\b", r"head\s+and\s+neck"], "Head and neck (face)", 9, "head_neck"),
    ([r"perineum", r"genitalia", r"groin"], "Perineum", 1, "perineum"),
    # Sub-regions (only matched if the broad parent wasn't already matched)
    ([r"anterior\s+chest\b"], "Anterior chest", 9, "anterior_torso_sub"),
    ([r"anterior\s+abdomen\b", r"\babdomen\b"], "Anterior abdomen", 9, "anterior_torso_sub"),
    ([r"right\s+thigh"], "Right thigh", 9, "right_lower_sub"),
    ([r"left\s+thigh"], "Left thigh", 9, "left_lower_sub"),
    ([r"right\s+forearm"], "Right forearm", 4.5, "right_upper_sub"),
    ([r"left\s+forearm"], "Left forearm", 4.5, "left_upper_sub"),
    ([r"right\s+hand"], "Right hand", 4.5, "right_upper_sub"),
    ([r"left\s+hand"], "Left hand", 4.5, "left_upper_sub"),
    ([r"right\s+lower\s+leg"], "Right lower leg", 9, "right_lower_sub"),
    ([r"left\s+lower\s+leg"], "Left lower leg", 9, "left_lower_sub"),
    ([r"right\s+foot"], "Right foot", 4.5, "right_lower_sub"),
    ([r"left\s+foot"], "Left foot", 4.5, "left_lower_sub"),
]

# Mapping: if a parent group is matched, these sub-groups should be excluded
PARENT_CHILD_MAP = {
    "anterior_torso": ["anterior_torso_sub"],
    "posterior_torso": [],
    "right_upper": ["right_upper_sub"],
    "left_upper": ["left_upper_sub"],
    "right_lower": ["right_lower_sub"],
    "left_lower": ["left_lower_sub"],
    "head_neck": [],
    "perineum": [],
}


def classify_burn_severity(tbsa, burn_depth="partial-thickness"):
    """Classify burn severity based on TBSA and depth."""
    if burn_depth in ["full-thickness", "third-degree"]:
        if tbsa >= 10:
            return "Major/Critical"
        elif tbsa >= 5:
            return "Moderate"
        else:
            return "Minor"
    else:
        if tbsa > 20:
            return "Major/Critical"
        elif tbsa >= 10:
            return "Moderate"
        else:
            return "Minor"


def needs_fluid_resuscitation(tbsa, burn_depth="partial-thickness"):
    """Determine if formal fluid resuscitation is indicated."""
    if burn_depth in ["full-thickness", "third-degree"]:
        return tbsa >= 10
    else:
        return tbsa > 20


def parse_tbsa_from_text(text):
    """Try to extract explicit TBSA percentages from clinical text."""
    if not text:
        return None
    patterns = [
        r'(?:approximately|approx|~|about)?\s*(\d+(?:\.\d+)?)\s*%\s*TBSA',
        r'TBSA\s*(?:approximately|approx|~|about)?\s*(\d+(?:\.\d+)?)\s*%',
        r'(\d+(?:\.\d+)?)\s*%\s*(?:TBSA|total\s+body\s+surface)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def parse_burn_regions_from_text(text):
    """Parse burn regions from clinical text and map to Rule of Nines."""
    if not text:
        return []
    
    text_lower = text.lower()
    found_regions = []
    matched_groups = set()  # Track which parent groups have been matched
    excluded_groups = set()  # Track groups excluded because parent was matched
    
    for keywords, region_name, tbsa_value, parent_group in REGION_KEYWORDS:
        # Skip if this group is excluded by a parent match
        if parent_group in excluded_groups:
            continue
        
        for kw_pattern in keywords:
            match = re.search(kw_pattern, text_lower)
            if match:
                found_regions.append({
                    "region": region_name,
                    "tbsa_percentage": tbsa_value,
                    "matched_text": match.group()
                })
                matched_groups.add(parent_group)
                # If this is a broad/parent region, exclude its children
                if parent_group in PARENT_CHILD_MAP:
                    for child in PARENT_CHILD_MAP[parent_group]:
                        excluded_groups.add(child)
                break
    
    return found_regions


def parse_burn_depth(text):
    """Determine burn depth from clinical text."""
    if not text:
        return "unknown"
    text_lower = text.lower()
    if "full-thickness" in text_lower or "third-degree" in text_lower or "3rd degree" in text_lower:
        return "full-thickness"
    elif "partial-thickness" in text_lower or "second-degree" in text_lower or "2nd degree" in text_lower:
        return "partial-thickness"
    elif "superficial" in text_lower or "first-degree" in text_lower or "1st degree" in text_lower:
        return "superficial"
    return "unknown"


def extract_records_from_sql_result(sql_result):
    """Extract the actual records from various SQL result formats."""
    # Try to parse as JSON string first
    if isinstance(sql_result, str):
        try:
            data = json.loads(sql_result)
        except json.JSONDecodeError:
            return []
    else:
        data = sql_result
    
    # If it's a dict, try to get 'result' key
    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return extract_records_from_sql_result(inner)
        # If dict has clinical fields directly, return as list
        if "chief_complaints" in data or "physical_examination" in data:
            return [data]
        return []
    
    # If it's a list
    if isinstance(data, list):
        if len(data) == 0:
            return []
        # Check if it's a list of records with clinical fields
        first = data[0]
        if isinstance(first, dict):
            if "chief_complaints" in first or "physical_examination" in first:
                return data
            # Might be a wrapper with 'result' or 'sql_id'
            if "result" in first:
                inner = first["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except json.JSONDecodeError:
                        return []
                if isinstance(inner, list):
                    return inner
                elif isinstance(inner, dict):
                    return [inner]
        return []
    
    return []


async def main():
    parser = argparse.ArgumentParser(description="Rule of Nines TBSA Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    
    patient_id = args.patient_id
    
    # Initialize MCP Manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    # Query admission record for burn details
    sql_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT chief_complaints, present_illness, physical_examination, 
                   admission_diagnosis, initial_diagnosis 
                   FROM admission_record 
                   WHERE patient_id = '{patient_id}' 
                   LIMIT 5"""
        }
    )
    
    # Debug: print raw result type and content
    print(f"DEBUG: sql_result type: {type(sql_result)}", file=sys.stderr)
    print(f"DEBUG: sql_result (first 500 chars): {str(sql_result)[:500]}", file=sys.stderr)
    
    # Extract records from the SQL result
    records = extract_records_from_sql_result(sql_result)
    
    print(f"DEBUG: extracted records count: {len(records)}", file=sys.stderr)
    if records:
        print(f"DEBUG: first record keys: {list(records[0].keys()) if isinstance(records[0], dict) else 'not a dict'}", file=sys.stderr)
    
    if not records:
        print(f"No admission records found for patient {patient_id}")
        await manager.cleanup()
        return
    
    # Combine all clinical text for analysis
    record = records[0]
    clinical_text = " ".join([
        str(record.get("chief_complaints", "") or ""),
        str(record.get("present_illness", "") or ""),
        str(record.get("physical_examination", "") or ""),
        str(record.get("admission_diagnosis", "") or ""),
        str(record.get("initial_diagnosis", "") or ""),
    ])
    
    print(f"DEBUG: clinical_text (first 300 chars): {clinical_text[:300]}", file=sys.stderr)
    
    # Parse burn depth
    burn_depth = parse_burn_depth(clinical_text)
    
    # Parse burn regions
    burn_regions = parse_burn_regions_from_text(clinical_text)
    
    print(f"DEBUG: burn_depth: {burn_depth}", file=sys.stderr)
    print(f"DEBUG: burn_regions: {burn_regions}", file=sys.stderr)
    
    # Calculate total TBSA
    total_tbsa_from_regions = sum(r["tbsa_percentage"] for r in burn_regions)
    
    # Check if there's an explicit TBSA in the text
    explicit_tbsa = parse_tbsa_from_text(clinical_text)
    
    print(f"DEBUG: tbsa_from_regions: {total_tbsa_from_regions}", file=sys.stderr)
    print(f"DEBUG: explicit_tbsa: {explicit_tbsa}", file=sys.stderr)
    
    # Use explicit TBSA if available and reasonable, otherwise use calculated
    if explicit_tbsa is not None and explicit_tbsa > 0:
        total_tbsa = explicit_tbsa
    else:
        total_tbsa = total_tbsa_from_regions
    
    # Classify severity
    severity = classify_burn_severity(total_tbsa, burn_depth)
    
    # Determine if fluid resuscitation is needed
    fluid_resus = needs_fluid_resuscitation(total_tbsa, burn_depth)
    
    # Build result
    result = {
        "patient_id": patient_id,
        "burn_depth": burn_depth,
        "burn_regions": burn_regions,
        "tbsa_from_rule_of_nines": total_tbsa_from_regions,
        "explicit_tbsa_documented": explicit_tbsa,
        "total_tbsa_percentage": total_tbsa,
        "severity_classification": severity,
        "formal_fluid_resuscitation_indicated": fluid_resus,
        "clinical_significance": (
            f"This is a {severity.lower()} burn. "
            f"Formal fluid resuscitation IS required (TBSA > 20% for partial-thickness burns). "
            f"Consider Parkland formula for fluid calculation and early burn center referral."
            if fluid_resus
            else f"This is a {severity.lower()} burn. "
                 f"Formal fluid resuscitation may not be required. "
                 f"Monitor closely and consider IV fluids based on clinical status."
        )
    }
    
    print(json.dumps(result, indent=2))
    
    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())