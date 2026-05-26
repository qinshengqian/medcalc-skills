import argparse
import math
import os
import asyncio
import json
import sys
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Robustly parse MCP tool result into a list of row dicts."""
    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    # Handle the SQL result wrapper: [{'sql_id': 0, 'result': [...rows...]}]
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and 'result' in first:
            inner = first['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                return inner

    # If it's a dict with a 'result' key, unwrap
    if isinstance(result, dict) and 'result' in result:
        inner = result['result']
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                return []
        else:
            result = inner

    # Now result should be a list of dicts
    if isinstance(result, list):
        return result

    return []


async def get_lab_values(patient_id: str):
    """Query albumin and bilirubin from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query albumin and total bilirubin
    query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%albumin%' OR test_item_name ILIKE '%bilirubin%')
      AND is_valid = true
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the result
    rows = parse_mcp_result(result)

    albumin = None
    bilirubin = None
    albumin_unit = None
    bilirubin_unit = None

    for row in rows:
        item_name = row.get("test_item_name", "")
        item_name_lower = item_name.lower()
        test_result = row.get("test_result", "")
        unit = row.get("unit", "")
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        if "albumin" in item_name_lower and albumin is None:
            albumin = value
            albumin_unit = unit
        elif "bilirubin" in item_name_lower and "direct" not in item_name_lower and bilirubin is None:
            bilirubin = value
            bilirubin_unit = unit

    return albumin, bilirubin, albumin_unit, bilirubin_unit


def calculate_albi(albumin_g_dL: float, bilirubin_mg_dL: float):
    """
    Calculate ALBI score and grade.

    Formula: ALBI = 0.66 * log10(bilirubin_µmol/L) - 0.085 * (albumin_g/L)

    Conversions:
      - Bilirubin: mg/dL → µmol/L (multiply by 17.1)
      - Albumin: g/dL → g/L (multiply by 10)

    Grading:
      - Grade 1: ALBI ≤ -2.60
      - Grade 2: -2.60 < ALBI ≤ -1.39
      - Grade 3: ALBI > -1.39
    """
    bilirubin_umol_L = bilirubin_mg_dL * 17.1
    albumin_g_L = albumin_g_dL * 10

    albi_score = (0.66 * math.log10(bilirubin_umol_L)) + (-0.085 * albumin_g_L)

    if albi_score <= -2.60:
        albi_grade = 1
    elif albi_score <= -1.39:
        albi_grade = 2
    else:
        albi_grade = 3

    return albi_score, albi_grade


async def main():
    parser = argparse.ArgumentParser(description="ALBI Grade Calculator for HCC")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get lab values from EHR
    albumin, bilirubin, albumin_unit, bilirubin_unit = await get_lab_values(patient_id)

    if albumin is None or bilirubin is None:
        missing = []
        if albumin is None:
            missing.append("Albumin")
        if bilirubin is None:
            missing.append("Total Bilirubin")
        print(f"ERROR: Missing required lab values: {', '.join(missing)}")
        sys.exit(1)

    # Normalize units - ALBI formula expects albumin in g/dL and bilirubin in mg/dL
    # Convert if necessary
    if albumin_unit and "g/l" in albumin_unit.lower():
        albumin = albumin / 10  # g/L to g/dL
    if bilirubin_unit and "umol" in bilirubin_unit.lower():
        bilirubin = bilirubin / 17.1  # µmol/L to mg/dL

    print("=" * 60)
    print("ALBI (Albumin-Bilirubin) Grade for Hepatocellular Carcinoma")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Albumin: {albumin} g/dL")
    print(f"Total Bilirubin: {bilirubin} mg/dL")
    print()

    # Calculate ALBI
    albi_score, albi_grade = calculate_albi(albumin, bilirubin)

    print(f"ALBI Score: {albi_score:.4f}")
    print(f"ALBI Grade: {albi_grade}")
    print()

    # Interpretation
    interpretations = {
        1: "Preserved liver function; suitable for surgical resection, transplant, or aggressive locoregional therapies.",
        2: "Moderate liver dysfunction; TACE, targeted therapy, or immunotherapy may be appropriate; surgical options carry higher risk.",
        3: "Severe liver dysfunction; best supportive care or palliative approaches; poor prognosis with any intervention."
    }
    print(f"Interpretation: {interpretations[albi_grade]}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())