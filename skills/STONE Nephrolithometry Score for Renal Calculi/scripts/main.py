#!/usr/bin/env python3
"""
STONE Nephrolithometry Score for Renal Calculi

Predicts severity and stone-free probability of kidney stone based on
radiological criteria (Stone size, Tract length, Obstruction,
Number of calyces, Essence/density).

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


async def query_exam_data(patient_id: str) -> list:
    """Query the EHR database for CT exam findings related to kidney stones."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT exam_findings, exam_conclusion, exam_tech,
           intact_exam_report, summary_note, radiology_note
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = TRUE
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the MCP result format
    # The result can be a string containing JSON or already parsed
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    # Handle the nested structure: [{"sql_id": 0, "result": [...]}]
    rows = []
    if isinstance(result, list):
        for item in result:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, str):
                    try:
                        rows.extend(json.loads(inner))
                    except json.JSONDecodeError:
                        pass
            elif isinstance(item, dict):
                rows.append(item)
    elif isinstance(result, dict) and "result" in result:
        inner = result["result"]
        if isinstance(inner, list):
            rows.extend(inner)
    elif isinstance(result, dict):
        rows.append(result)

    return rows


def extract_text_fields(rows: list) -> str:
    """Extract and combine relevant text fields from exam report rows."""
    target_keys = [
        'exam_findings', 'exam_conclusion', 'exam_tech',
        'intact_exam_report', 'summary_note', 'radiology_note'
    ]
    texts = []
    for row in rows:
        if isinstance(row, dict):
            for key in target_keys:
                val = row.get(key, "")
                if val:
                    texts.append(str(val))
    return " ".join(texts)


def parse_stone_data(combined_text: str) -> dict:
    """Parse CT exam findings text to extract STONE score parameters."""
    parsed = {
        "stone_area_mm2": None,
        "tract_length_mm": None,
        "hydronephrosis": None,
        "num_calyces": None,
        "staghorn": False,
        "stone_density_hu": None
    }

    text = combined_text.lower()

    # Parse stone dimensions (e.g., "22 x 20 mm" or "22x20mm")
    dim_match = re.search(r'(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)\s*mm', text)
    if dim_match:
        length = float(dim_match.group(1))
        width = float(dim_match.group(2))
        parsed["stone_area_mm2"] = length * width
    else:
        # Try to find explicit area (e.g., "area ~440 mm^2")
        area_match = re.search(r'area\s*~?(\d+(?:\.\d+)?)\s*mm', text)
        if area_match:
            parsed["stone_area_mm2"] = float(area_match.group(1))

    # Parse skin-to-stone distance / tract length
    ssd_match = re.search(
        r'skin.to.stone[^0-9]*(\d+(?:\.\d+)?)\s*mm', text
    )
    if ssd_match:
        parsed["tract_length_mm"] = float(ssd_match.group(1))
    else:
        # Alternative: "tract length" or "SSD"
        alt_match = re.search(
            r'(?:tract\.?length|ssd)[^0-9]*(\d+(?:\.\d+)?)\s*mm', text
        )
        if alt_match:
            parsed["tract_length_mm"] = float(alt_match.group(1))

    # Parse hydronephrosis severity
    if re.search(r'severe\s*hydronephrosis', text):
        parsed["hydronephrosis"] = "severe"
    elif re.search(r'moderate\s*hydronephrosis', text):
        parsed["hydronephrosis"] = "moderate"
    elif re.search(r'mild\s*hydronephrosis', text):
        parsed["hydronephrosis"] = "mild"
    elif re.search(r'hydronephrosis', text):
        parsed["hydronephrosis"] = "present"
    else:
        parsed["hydronephrosis"] = "none"

    # Parse number of calyces (match both 'calyx' and 'calyces')
    calyx_match = re.search(r'(\d+)\s*calyc(?:es|x)', text)
    if calyx_match:
        parsed["num_calyces"] = int(calyx_match.group(1))

    # Parse staghorn
    if re.search(r'staghorn', text):
        if re.search(r'no\s+(?:full\s+)?staghorn|without\s+staghorn', text):
            parsed["staghorn"] = False
        else:
            parsed["staghorn"] = True

    # Parse stone density in HU
    # Match patterns like "density approximately 1100 HU" or "~1100 HU"
    hu_match = re.search(
        r'(?:density|hounsfield)[^0-9]*(\d{2,4})\s*hu', text
    )
    if hu_match:
        parsed["stone_density_hu"] = float(hu_match.group(1))
    else:
        # Alternative: just a number followed by HU
        hu_match2 = re.search(r'(\d{2,4})\s*hu', text)
        if hu_match2:
            parsed["stone_density_hu"] = float(hu_match2.group(1))

    return parsed


def calculate_stone_score(
    stone_area_mm2: float,
    tract_length_mm: float,
    hydronephrosis: str,
    num_calyces: int,
    stone_density_hu: float,
    staghorn: bool
) -> dict:
    """
    Calculate the STONE Nephrolithometry Score.

    Parameters:
        stone_area_mm2: Stone area in mm² (length × width)
        tract_length_mm: Skin-to-stone distance in mm
        hydronephrosis: 'none', 'mild', 'moderate', 'severe', or 'present'
        num_calyces: Number of calyces involved
        stone_density_hu: Stone density in Hounsfield Units
        staghorn: Whether staghorn configuration is present

    Returns:
        Dictionary with individual component scores and total score
    """

    # 1. Stone Size (S)
    if stone_area_mm2 <= 399:
        stone_size_score = 1
    elif stone_area_mm2 <= 799:
        stone_size_score = 2
    elif stone_area_mm2 <= 1599:
        stone_size_score = 3
    else:
        stone_size_score = 4

    # 2. Tract Length (T)
    if tract_length_mm <= 100:
        tract_length_score = 1
    else:
        tract_length_score = 2

    # 3. Obstruction (O)
    if hydronephrosis in ("none", "mild"):
        obstruction_score = 1
    elif hydronephrosis in ("moderate", "severe", "present"):
        obstruction_score = 2
    else:
        obstruction_score = 1

    # 4. Number of Calyces (N)
    if staghorn:
        num_calyces_score = 3
    elif num_calyces is not None:
        if num_calyces <= 2:
            num_calyces_score = 1
        elif num_calyces == 3:
            num_calyces_score = 2
        else:
            num_calyces_score = 3
    else:
        num_calyces_score = 1  # default

    # 5. Essence (E) - stone density
    if stone_density_hu <= 950:
        essence_score = 1
    else:
        essence_score = 2

    total_score = (
        stone_size_score
        + tract_length_score
        + obstruction_score
        + num_calyces_score
        + essence_score
    )

    # Determine complexity category
    if total_score <= 6:
        complexity = "Low"
        interpretation = "Highest stone-free rates after PCNL"
    elif total_score <= 8:
        complexity = "Moderate"
        interpretation = "Intermediate stone-free rates after PCNL"
    else:
        complexity = "High"
        interpretation = (
            "Lower stone-free rates after PCNL; "
            "counsel about possible need for additional interventions"
        )

    return {
        "total_score": total_score,
        "complexity": complexity,
        "interpretation": interpretation,
        "components": {
            "stone_size": {
                "area_mm2": stone_area_mm2,
                "score": stone_size_score
            },
            "tract_length": {
                "distance_mm": tract_length_mm,
                "score": tract_length_score
            },
            "obstruction": {
                "hydronephrosis": hydronephrosis,
                "score": obstruction_score
            },
            "num_calyces": {
                "count": num_calyces,
                "staghorn": staghorn,
                "score": num_calyces_score
            },
            "essence": {
                "density_hu": stone_density_hu,
                "score": essence_score
            }
        }
    }


async def main_async(patient_id: str):
    """Main entry point for STONE score calculation."""
    # Query exam data from EHR
    rows = await query_exam_data(patient_id)

    # Extract and combine text fields
    combined_text = extract_text_fields(rows)

    if not combined_text:
        print("ERROR: No examination report data found for this patient.")
        return None

    # Parse stone parameters from exam text
    parsed = parse_stone_data(combined_text)

    print("=== Parsed STONE Parameters ===")
    for k, v in parsed.items():
        print(f"  {k}: {v}")

    # Use parsed values with sensible defaults for missing data
    stone_area = parsed["stone_area_mm2"] or 0.0
    tract_length = parsed["tract_length_mm"] or 100.0
    hydronephrosis = parsed["hydronephrosis"] or "none"
    num_calyces = parsed["num_calyces"] or 1
    density = parsed["stone_density_hu"] or 950.0
    staghorn = parsed["staghorn"] or False

    # Calculate the STONE score
    result = calculate_stone_score(
        stone_area_mm2=stone_area,
        tract_length_mm=tract_length,
        hydronephrosis=hydronephrosis,
        num_calyces=num_calyces,
        stone_density_hu=density,
        staghorn=staghorn
    )

    # Print results
    print()
    print("=" * 60)
    print("STONE NEPHROLITHOMETRY SCORE")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Component Scores ---")
    comp = result["components"]
    print(f"S - Stone Size:     {comp['stone_size']['area_mm2']:.0f} mm² → {comp['stone_size']['score']} pt(s)")
    print(f"T - Tract Length:   {comp['tract_length']['distance_mm']:.0f} mm → {comp['tract_length']['score']} pt(s)")
    print(f"O - Obstruction:    {comp['obstruction']['hydronephrosis']} hydronephrosis → {comp['obstruction']['score']} pt(s)")
    print(f"N - Num of Calyces: {comp['num_calyces']['count']} calyce(s), staghorn={comp['num_calyces']['staghorn']} → {comp['num_calyces']['score']} pt(s)")
    print(f"E - Essence:        {comp['essence']['density_hu']:.0f} HU → {comp['essence']['score']} pt(s)")
    print()
    print(f"Total STONE Score:  {result['total_score']} / 13")
    print(f"Complexity:         {result['complexity']}")
    print(f"Interpretation:     {result['interpretation']}")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="STONE Nephrolithometry Score Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient identifier"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
