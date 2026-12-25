import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


def parse_sql_result(result):
    """Parse SQL result from MCP executor.
    Expected format: [{"sql_id": 0, "result": [{"test_result": "2.2"}]}]
    """
    if result is None:
        return None
    
    try:
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result
    except (json.JSONDecodeError, TypeError):
        return None
    
    if isinstance(parsed, list) and len(parsed) > 0:
        outer = parsed[0]
        if isinstance(outer, dict) and "result" in outer:
            inner = outer["result"]
            if isinstance(inner, list) and len(inner) > 0:
                row = inner[0]
                if isinstance(row, dict) and "test_result" in row:
                    val = row["test_result"]
                    return float(val) if val is not None else None
                elif isinstance(row, (list, tuple)):
                    return float(row[0]) if row[0] is not None else None
            elif isinstance(inner, dict):
                val = inner.get("test_result")
                return float(val) if val is not None else None
        elif isinstance(outer, dict):
            val = list(outer.values())[0]
            return float(val) if val is not None else None
    return None


async def main():
    parser = argparse.ArgumentParser(description='TmP/GFR Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query serum phosphate
    sp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND test_item_name = 'Phosphate'
            AND is_valid = true
            ORDER BY report_time DESC LIMIT 1"""
        }
    )

    # Query urine phosphate
    up_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND test_item_name = 'Phosphate, urine (spot)'
            AND is_valid = true
            ORDER BY report_time DESC LIMIT 1"""
        }
    )

    # Query serum creatinine
    scr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND test_item_name = 'Creatinine'
            AND is_valid = true
            ORDER BY report_time DESC LIMIT 1"""
        }
    )

    # Query urine creatinine
    ucr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_result FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND test_item_name = 'Creatinine, urine (spot)'
            AND is_valid = true
            ORDER BY report_time DESC LIMIT 1"""
        }
    )

    await manager.cleanup()

    serum_phosphate = parse_sql_result(sp_result)
    urine_phosphate = parse_sql_result(up_result)
    serum_creatinine = parse_sql_result(scr_result)
    urine_creatinine = parse_sql_result(ucr_result)

    print(f"Patient ID: {patient_id}")
    print(f"Serum Phosphate: {serum_phosphate} mg/dL")
    print(f"Urine Phosphate: {urine_phosphate} mg/dL")
    print(f"Serum Creatinine: {serum_creatinine} mg/dL")
    print(f"Urine Creatinine: {urine_creatinine} mg/dL")
    print()

    if any(v is None for v in [serum_phosphate, urine_phosphate, serum_creatinine, urine_creatinine]):
        print("ERROR: Missing required lab values.")
        return

    # Calculate Fractional Excretion of Phosphate (FeP)
    fe_phosphate = (urine_phosphate * serum_creatinine) / (serum_phosphate * urine_creatinine)

    # Calculate TmP/GFR
    tmp_gfr = serum_phosphate * (1 - fe_phosphate)

    # Equivalent formula: TmP/GFR = Sp - (Up x Scr) / Ucr
    tmp_gfr_alt = serum_phosphate - (urine_phosphate * serum_creatinine) / urine_creatinine

    print(f"Fractional Excretion of Phosphate (FeP): {fe_phosphate:.4f} ({fe_phosphate*100:.2f}%)")
    print(f"TmP/GFR = Sp x (1 - FeP) = {serum_phosphate} x (1 - {fe_phosphate:.4f}) = {tmp_gfr:.2f} mg/dL")
    print(f"TmP/GFR (alt) = Sp - (Up*Scr)/Ucr = {serum_phosphate} - ({urine_phosphate}*{serum_creatinine})/{urine_creatinine} = {tmp_gfr_alt:.2f} mg/dL")
    print()

    # Interpretation
    if tmp_gfr < 2.5:
        interpretation = "LOW - Indicates renal phosphate wasting. Consistent with PTH-mediated phosphate loss (e.g., primary hyperparathyroidism) or FGF23-mediated disorders."
    elif tmp_gfr > 4.2:
        interpretation = "HIGH - Indicates appropriate or enhanced renal phosphate reabsorption. Non-renal causes of hypophosphatemia should be considered."
    else:
        interpretation = "NORMAL - Renal phosphate handling appears appropriate for the serum phosphate level."

    print(f"Normal TmP/GFR range: ~2.5-4.2 mg/dL")
    print(f"Interpretation: {interpretation}")


if __name__ == "__main__":
    asyncio.run(main())