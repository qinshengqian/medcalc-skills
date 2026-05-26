#!/usr/bin/env python3
"""
Child-Pugh Score for Cirrhosis Mortality Calculator

Calculates the Child-Pugh score based on:
1. Total Bilirubin (mg/dL)
2. Serum Albumin (g/dL)
3. INR
4. Ascites status
5. Hepatic Encephalopathy grade

Uses patient data from the EHR database.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def extract_rows(raw_data) -> list:
    """Extract rows from the MCP SQL response format.
    
    The MCP run_read_only_sql tool returns:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    or
    "[{...}]", "[{...}]" (JSON string of the above)
    """
    if isinstance(raw_data, str):
        try:
            parsed = json.loads(raw_data)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw_data

    # Handle the [{"sql_id": 0, "result": [...]}] format
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except json.JSONDecodeError:
                    return []
            elif isinstance(inner, list):
                return inner
            else:
                return []

    # Fallback: treat as direct row list
    if isinstance(parsed, list):
        return parsed

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch relevant lab and clinical data for the patient from the EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        lab_query = """
        SELECT test_item_name, test_result, unit
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
        AND (test_item_name ILIKE '%bilirubin%'
             OR test_item_name ILIKE '%albumin%'
             OR test_item_name ILIKE '%INR%')
        ORDER BY report_time DESC;
        """.format(patient_id=patient_id)

        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": lab_query}
        )

        admit_query = """
        SELECT physical_examination, document_content
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        ORDER BY create_time DESC
        LIMIT 1;
        """.format(patient_id=patient_id)

        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": admit_query}
        )

        return {
            "lab_data": lab_result,
            "admit_data": admit_result
        }
    finally:
        await manager.cleanup()


def parse_lab_values(lab_data) -> dict:
    """Parse lab results from the SQL query output."""
    values = {}
    rows = extract_rows(lab_data)

    for row in rows:
        test_name = row.get("test_item_name", "").lower()
        test_val = row.get("test_result")
        if test_val is None:
            continue

        try:
            value = float(test_val)
        except (ValueError, TypeError):
            continue

        if "bilirubin" in test_name and "bilirubin" not in values:
            values["total_bilirubin"] = value
        elif "albumin" in test_name and "albumin" not in values:
            values["albumin"] = value
        elif "inr" in test_name and "inr" not in values:
            values["inr"] = value

    return values


def parse_clinical_text(admit_data) -> str:
    """Extract clinical text from admission data for ascites/encephalopathy assessment."""
    rows = extract_rows(admit_data)
    text_parts = []
    for row in rows:
        for key in ["physical_examination", "document_content"]:
            val = row.get(key, "") or ""
            text_parts.append(str(val))
    return " ".join(text_parts)


def assess_ascites(clinical_text: str) -> str:
    """Assess ascites status from clinical documentation."""
    text_lower = clinical_text.lower()

    if "no ascites" in text_lower or "absent ascites" in text_lower:
        return "none"
    elif "moderate" in text_lower and "ascites" in text_lower:
        return "moderate_severe"
    elif "mild" in text_lower and "ascites" in text_lower:
        return "slight"
    elif "ascites" in text_lower:
        return "slight"

    return "none"


def assess_encephalopathy(clinical_text: str) -> str:
    """Assess hepatic encephalopathy grade from clinical documentation."""
    text_lower = clinical_text.lower()

    if "no encephalopathy" in text_lower or "no asterixis" in text_lower:
        return "none"
    elif "grade 3" in text_lower or "grade 4" in text_lower or "severe encephalopathy" in text_lower:
        return "grade3_4"
    elif "grade 1" in text_lower or "grade 2" in text_lower or "mild encephalopathy" in text_lower:
        return "grade1_2"
    elif "encephalopathy" in text_lower:
        return "grade1_2"

    if "confusion" in text_lower or "disoriented" in text_lower:
        return "grade1_2"

    return "none"


def calculate_child_pugh(bilirubin: float, albumin: float, inr: float,
                         ascites: str, encephalopathy: str) -> dict:
    """Calculate the Child-Pugh score."""

    # 1. Total Bilirubin scoring
    if bilirubin < 2.0:
        bilirubin_score = 1
    elif bilirubin <= 3.0:
        bilirubin_score = 2
    else:
        bilirubin_score = 3

    # 2. Albumin scoring
    if albumin > 3.5:
        albumin_score = 1
    elif albumin >= 2.8:
        albumin_score = 2
    else:
        albumin_score = 3

    # 3. INR scoring
    if inr < 1.3:
        inr_score = 1
    elif inr <= 1.5:
        inr_score = 2
    else:
        inr_score = 3

    # 4. Ascites scoring
    ascites_score_map = {"none": 1, "slight": 2, "moderate_severe": 3}
    ascites_score = ascites_score_map.get(ascites, 1)

    # 5. Encephalopathy scoring
    enceph_score_map = {"none": 1, "grade1_2": 2, "grade3_4": 3}
    encephalopathy_score = enceph_score_map.get(encephalopathy, 1)

    total = bilirubin_score + albumin_score + inr_score + ascites_score + encephalopathy_score

    if total <= 6:
        child_class = "A"
    elif total <= 9:
        child_class = "B"
    else:
        child_class = "C"

    return {
        "components": {
            "total_bilirubin": {"value": bilirubin, "unit": "mg/dL", "score": bilirubin_score},
            "albumin": {"value": albumin, "unit": "g/dL", "score": albumin_score},
            "inr": {"value": inr, "score": inr_score},
            "ascites": {"value": ascites, "score": ascites_score},
            "encephalopathy": {"value": encephalopathy, "score": encephalopathy_score}
        },
        "total_score": total,
        "class": child_class,
        "interpretation": {
            "A": "Low mortality risk (~100% 1-year, ~85% 2-year survival)",
            "B": "Moderate mortality risk (~80% 1-year, ~45% 2-year survival)",
            "C": "High mortality risk (~45% 1-year, ~10% 2-year survival)"
        }[child_class]
    }


async def main(patient_id: str):
    """Main function to calculate Child-Pugh score for a given patient."""
    data = await get_patient_data(patient_id)

    lab_values = parse_lab_values(data.get("lab_data", ""))
    clinical_text = parse_clinical_text(data.get("admit_data", ""))

    bilirubin = lab_values.get("total_bilirubin", None)
    albumin = lab_values.get("albumin", None)
    inr = lab_values.get("inr", None)

    if bilirubin is None or albumin is None or inr is None:
        print("ERROR: Required lab values (bilirubin, albumin, INR) not found in patient data.", file=sys.stderr)
        sys.exit(1)

    ascites = assess_ascites(clinical_text)
    encephalopathy = assess_encephalopathy(clinical_text)

    result = calculate_child_pugh(bilirubin, albumin, inr, ascites, encephalopathy)

    print("=" * 60)
    print("Child-Pugh Score for Cirrhosis Mortality")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Component Scores:")
    print(f"  Total Bilirubin:  {result['components']['total_bilirubin']['value']} {result['components']['total_bilirubin']['unit']} -> Score {result['components']['total_bilirubin']['score']}")
    print(f"  Albumin:          {result['components']['albumin']['value']} {result['components']['albumin']['unit']} -> Score {result['components']['albumin']['score']}")
    print(f"  INR:              {result['components']['inr']['value']} -> Score {result['components']['inr']['score']}")
    print(f"  Ascites:          {result['components']['ascites']['value']} -> Score {result['components']['ascites']['score']}")
    print(f"  Encephalopathy:   {result['components']['encephalopathy']['value']} -> Score {result['components']['encephalopathy']['score']}")
    print()
    print(f"Total Child-Pugh Score: {result['total_score']}")
    print(f"Child-Pugh Class: {result['class']}")
    print(f"Interpretation: {result['interpretation']}")
    print("=" * 60)

    print()
    print("JSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Child-Pugh Score for Cirrhosis Mortality")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
