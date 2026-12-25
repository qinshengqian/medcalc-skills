import argparse
import math
import os
import asyncio
import json
from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str):
    """Query albumin and bilirubin from the laboratory_result table."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%albumin%' OR test_item_name ILIKE '%bilirubin%' OR test_item_name ILIKE '%ALB%' OR test_item_name ILIKE '%TBIL%')
      AND is_valid = true
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_lab_results(raw_result):
    """Parse the SQL result to extract albumin and bilirubin values."""
    albumin = None
    bilirubin = None
    albumin_unit = None
    bilirubin_unit = None

    # Parse the result - handle JSON string from MCP
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except json.JSONDecodeError:
            data = raw_result
    else:
        data = raw_result

    # Navigate the result structure
    # Expected format: [{"sql_id": 0, "result": [{...rows...}]}]
    rows = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                if "result" in item:
                    inner = item["result"]
                    if isinstance(inner, list):
                        rows.extend(inner)
                    elif isinstance(inner, str):
                        try:
                            inner_parsed = json.loads(inner)
                            if isinstance(inner_parsed, list):
                                rows.extend(inner_parsed)
                        except json.JSONDecodeError:
                            pass
                elif "test_item_name" in item:
                    rows.append(item)
    elif isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, list):
                rows = inner
            elif isinstance(inner, str):
                try:
                    rows = json.loads(inner)
                except json.JSONDecodeError:
                    pass
        elif "rows" in data:
            rows = data["rows"]

    for row in rows:
        if isinstance(row, dict):
            name = row.get("test_item_name", "").lower()
            value = row.get("test_result")
            unit = row.get("unit", "")

            if "albumin" in name or name == "alb":
                albumin = float(value)
                albumin_unit = unit
            elif "total bilirubin" in name or "bilirubin" in name or name == "tbil":
                # Prefer total bilirubin over direct/conjugated
                if bilirubin is None or "total" in name:
                    bilirubin = float(value)
                    bilirubin_unit = unit

    return albumin, albumin_unit, bilirubin, bilirubin_unit


def calculate_albi(albumin_g_dL: float, bilirubin_mg_dL: float):
    """Calculate ALBI score and grade.

    Formula:
        ALBI = (log10[bilirubin_µmol/L] × 0.66) + (albumin_g/L × -0.085)

    Grade cutoffs:
        Grade 1: ≤ -2.60
        Grade 2: > -2.60 and ≤ -1.39
        Grade 3: > -1.39
    """
    # Convert units
    albumin_g_L = albumin_g_dL * 10  # g/dL → g/L
    bilirubin_umol_L = bilirubin_mg_dL * 17.1  # mg/dL → µmol/L

    # Calculate ALBI score
    log_bilirubin = math.log10(bilirubin_umol_L)
    albi_score = (log_bilirubin * 0.66) + (albumin_g_L * -0.085)

    # Determine grade
    if albi_score <= -2.60:
        albi_grade = 1
        grade_description = "Best liver function"
    elif albi_score <= -1.39:
        albi_grade = 2
        grade_description = "Moderate liver function"
    else:
        albi_grade = 3
        grade_description = "Worst liver function / severe liver dysfunction"

    return {
        "albumin_g_dL": albumin_g_dL,
        "albumin_g_L": albumin_g_L,
        "bilirubin_mg_dL": bilirubin_mg_dL,
        "bilirubin_umol_L": bilirubin_umol_L,
        "log10_bilirubin": round(log_bilirubin, 6),
        "albi_score": round(albi_score, 4),
        "albi_grade": albi_grade,
        "grade_description": grade_description
    }


async def main():
    parser = argparse.ArgumentParser(description="Calculate ALBI Grade for HCC")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch lab values from database
    raw_result = await get_lab_values(patient_id)

    # Parse lab results
    albumin, albumin_unit, bilirubin, bilirubin_unit = parse_lab_results(raw_result)

    if albumin is None or bilirubin is None:
        print(f"Error: Could not find required lab values for patient {patient_id}")
        if albumin is None:
            print("  - Missing: Albumin")
        if bilirubin is None:
            print("  - Missing: Total Bilirubin")
        return

    print(f"Patient ID: {patient_id}")
    print(f"Albumin: {albumin} {albumin_unit}")
    print(f"Total Bilirubin: {bilirubin} {bilirubin_unit}")
    print()

    # Calculate ALBI
    result = calculate_albi(albumin, bilirubin)

    print(f"--- ALBI Score Calculation ---")
    print(f"Albumin: {result['albumin_g_dL']} g/dL = {result['albumin_g_L']} g/L")
    print(f"Bilirubin: {result['bilirubin_mg_dL']} mg/dL = {result['bilirubin_umol_L']:.2f} µmol/L")
    print(f"log10(bilirubin): {result['log10_bilirubin']}")
    print(f"ALBI Score = (log10(bilirubin) × 0.66) + (albumin × -0.085)")
    print(f"ALBI Score = ({result['log10_bilirubin']} × 0.66) + ({result['albumin_g_L']} × -0.085)")
    print(f"ALBI Score = {result['albi_score']}")
    print()
    print(f"ALBI Grade: {result['albi_grade']} — {result['grade_description']}")


if __name__ == "__main__":
    asyncio.run(main())