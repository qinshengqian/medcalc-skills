import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the nested SQL result structure and return the list of row dicts."""
    data = raw_result
    # If it's a string, try to parse as JSON
    if isinstance(data, str):
        data = json.loads(data)
    # Structure is typically: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'result' in first:
            return first['result']
    # Fallback: return as-is if it's already a list of dicts
    if isinstance(data, list):
        return data
    return []


async def main():
    parser = argparse.ArgumentParser(description='Calculate Serum Ascites Albumin Gradient (SAAG)')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query all albumin results for this patient (both serum and ascitic fluid)
    query = f"""
    SELECT test_item_name, test_result, unit, sample_name, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%albumin%' OR test_item_name ILIKE '%白蛋白%')
      AND is_valid = true
    ORDER BY report_time DESC;
    """

    result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={'query': query}
    )

    await manager.cleanup()

    # Parse results
    rows = parse_sql_result(result)

    # Extract albumin values
    serum_albumin = None
    ascitic_albumin = None

    for row in rows:
        if not isinstance(row, dict):
            continue
        sample = row.get('sample_name', '').lower()
        test_result = row.get('test_result')
        if test_result is None:
            continue
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        if ('serum' in sample or 'blood' in sample or 'plasma' in sample) and serum_albumin is None:
            serum_albumin = value
        elif ('ascitic' in sample or 'ascites' in sample or 'peritoneal' in sample) and ascitic_albumin is None:
            ascitic_albumin = value

    # Calculate SAAG
    if serum_albumin is None or ascitic_albumin is None:
        print("ERROR: Could not retrieve both serum albumin and ascitic fluid albumin values.")
        if serum_albumin is None:
            print("  - Serum albumin: NOT FOUND")
        if ascitic_albumin is None:
            print("  - Ascitic fluid albumin: NOT FOUND")
        return

    saag = serum_albumin - ascitic_albumin
    saag_rounded = round(saag, 2)

    # Interpretation
    if saag_rounded >= 1.1:
        interpretation = "Portal hypertension-related ascites (SAAG >= 1.1 g/dL). Causes include cirrhosis, alcoholic hepatitis, cardiac ascites, Budd-Chiari syndrome, or portal vein thrombosis."
    else:
        interpretation = "Non-portal hypertension-related ascites (SAAG < 1.1 g/dL). Causes include peritoneal carcinomatosis, tuberculous peritonitis, pancreatic ascites, nephrotic syndrome, or biliary leak."

    # Output
    print("=" * 60)
    print("Serum Ascites Albumin Gradient (SAAG) Calculator")
    print("=" * 60)
    print(f"Patient ID:            {patient_id}")
    print(f"Serum Albumin:         {serum_albumin} g/dL")
    print(f"Ascitic Fluid Albumin: {ascitic_albumin} g/dL")
    print("-" * 60)
    print(f"SAAG:                  {saag_rounded} g/dL")
    print(f"Interpretation:        {interpretation}")
    print("=" * 60)


if __name__ == '__main__':
    asyncio.run(main())