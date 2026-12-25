#!/usr/bin/env python3
"""
International Prognostic Score for Asymptomatic Early-stage CLL (IPS-E)

Calculates the IPS-E score based on three prognostic variables:
1. Unmutated IGHV genes (+1 point)
2. Absolute lymphocyte count > 15 x 10^9/L (+1 point)
3. Palpable lymph nodes (+1 point)

Score ranges from 0 (low risk) to 3 (high risk).
"""

import os
import re
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


def extract_rows_from_mcp_result(mcp_result):
    """Extract rows from MCP SQL result, handling various formats."""
    rows = []
    if mcp_result is None:
        return rows

    # If it's a string, try to parse as JSON
    if isinstance(mcp_result, str):
        try:
            mcp_result = json.loads(mcp_result)
        except json.JSONDecodeError:
            return rows

    # If it's a dict with 'result' key
    if isinstance(mcp_result, dict):
        if 'result' in mcp_result:
            return extract_rows_from_mcp_result(mcp_result['result'])
        else:
            # It might be a single row dict
            return [mcp_result]

    # If it's a list
    if isinstance(mcp_result, list):
        for item in mcp_result:
            if isinstance(item, dict):
                # Check if it's a wrapper with sql_id/result
                if 'result' in item and 'sql_id' in item:
                    inner = item['result']
                    if isinstance(inner, list):
                        rows.extend(inner)
                    elif isinstance(inner, dict):
                        rows.append(inner)
                    elif isinstance(inner, str):
                        try:
                            parsed = json.loads(inner)
                            if isinstance(parsed, list):
                                rows.extend(parsed)
                            else:
                                rows.append(parsed)
                        except json.JSONDecodeError:
                            pass
                else:
                    rows.append(item)
            elif isinstance(item, str):
                try:
                    parsed = json.loads(item)
                    if isinstance(parsed, list):
                        rows.extend(parsed)
                    else:
                        rows.append(parsed)
                except json.JSONDecodeError:
                    pass

    return rows


def extract_text_from_rows(rows):
    """Extract all text content from rows for keyword searching."""
    texts = []
    for row in rows:
        if isinstance(row, dict):
            for v in row.values():
                if v is not None:
                    texts.append(str(v))
        else:
            texts.append(str(row))
    return " ".join(texts).lower()


async def fetch_and_parse_patient_data(patient_id: str) -> dict:
    """Fetch and parse relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # --- 1. IGHV Status ---
    ighv_query = f"""
    SELECT e.exam_findings, e.exam_conclusion, e.summary_note, e.exam_item_name
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
      AND (e.exam_findings ILIKE '%IGHV%'
           OR e.exam_conclusion ILIKE '%IGHV%'
           OR e.exam_item_name ILIKE '%IGHV%'
           OR e.summary_note ILIKE '%IGHV%')
    ORDER BY e.report_time DESC
    LIMIT 5;
    """

    ighv_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": ighv_query}
    )

    ighv_rows = extract_rows_from_mcp_result(ighv_raw)
    ighv_text = extract_text_from_rows(ighv_rows)

    ighv_status = "unknown"
    if "unmutated" in ighv_text:
        ighv_status = "unmutated"
    elif "mutated" in ighv_text and "unmutated" not in ighv_text:
        ighv_status = "mutated"

    # --- 2. Absolute Lymphocyte Count ---
    lymphocyte_query = f"""
    SELECT l.test_result, l.unit, l.test_item_name
    FROM laboratory_result l
    WHERE l.patient_id = '{patient_id}'
      AND l.test_item_name ILIKE '%lymphocyte%absolute%'
    ORDER BY l.report_time DESC
    LIMIT 1;
    """

    lymphocyte_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lymphocyte_query}
    )

    lymphocyte_rows = extract_rows_from_mcp_result(lymphocyte_raw)
    lymphocyte_count = None
    for row in lymphocyte_rows:
        if isinstance(row, dict):
            test_result = str(row.get("test_result", ""))
            match = re.search(r'[\d.]+', test_result)
            if match:
                lymphocyte_count = float(match.group())
                break

    # --- 3. Palpable Lymph Nodes ---
    lymph_nodes_query = f"""
    SELECT d.diagnosis_name, d.diagnosis_code
    FROM diagnostic_record d
    WHERE d.patient_id = '{patient_id}'
      AND (d.diagnosis_name ILIKE '%lymph node%'
           OR d.diagnosis_name ILIKE '%lymphaden%'
           OR d.diagnosis_code LIKE 'R59%')
    ORDER BY d.diagnosis_time DESC
    LIMIT 5;
    """

    lymph_nodes_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lymph_nodes_query}
    )

    lymph_nodes_rows = extract_rows_from_mcp_result(lymph_nodes_raw)
    lymph_nodes_text = extract_text_from_rows(lymph_nodes_rows)
    palpable_lymph_nodes = any(kw in lymph_nodes_text for kw in ["lymph node", "lymphaden", "enlarged lymph"])

    # Also check exam findings for palpable nodes
    exam_ln_query = f"""
    SELECT e.exam_findings, e.exam_conclusion, e.medical_history
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
      AND (e.exam_findings ILIKE '%lymph node%'
           OR e.exam_findings ILIKE '%lymphaden%'
           OR e.medical_history ILIKE '%lymph node%'
           OR e.medical_history ILIKE '%lymphaden%')
    ORDER BY e.report_time DESC
    LIMIT 5;
    """

    exam_ln_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_ln_query}
    )

    exam_ln_rows = extract_rows_from_mcp_result(exam_ln_raw)
    exam_ln_text = extract_text_from_rows(exam_ln_rows)
    if any(kw in exam_ln_text for kw in ["lymph node", "lymphaden"]):
        palpable_lymph_nodes = True

    await manager.cleanup()

    return {
        "ighv_status": ighv_status,
        "lymphocyte_count": lymphocyte_count,
        "palpable_lymph_nodes": palpable_lymph_nodes
    }


def calculate_ips_e(ighv_status: str, lymphocyte_count: float, palpable_lymph_nodes: bool) -> dict:
    """Calculate the IPS-E score and risk category."""
    score = 0
    details = []

    # Unmutated IGHV (+1 point)
    if ighv_status == "unmutated":
        score += 1
        details.append("Unmutated IGHV: +1")
    else:
        details.append(f"IGHV status ({ighv_status}): +0")

    # Absolute lymphocyte count > 15 x 10^9/L (+1 point)
    if lymphocyte_count is not None and lymphocyte_count > 15:
        score += 1
        details.append(f"Lymphocyte count {lymphocyte_count} x10^9/L (>15): +1")
    else:
        lymph_str = f"{lymphocyte_count}" if lymphocyte_count is not None else "unknown"
        details.append(f"Lymphocyte count {lymph_str} x10^9/L: +0")

    # Palpable lymph nodes (+1 point)
    if palpable_lymph_nodes:
        score += 1
        details.append("Palpable lymph nodes: +1")
    else:
        details.append("No palpable lymph nodes: +0")

    # Determine risk category
    if score == 0:
        risk_category = "Low"
    elif score == 1:
        risk_category = "Intermediate"
    else:  # score 2 or 3
        risk_category = "High"

    # Treatment-free survival estimates based on published data (Condoluci et al., Blood 2020)
    tfs_estimates = {
        0: {"2yr": "~95%", "5yr": "~80%"},
        1: {"2yr": "~85%", "5yr": "~55%"},
        2: {"2yr": "~65%", "5yr": "~30%"},
        3: {"2yr": "~50%", "5yr": "~20%"}
    }

    tfs = tfs_estimates.get(score, {"2yr": "N/A", "5yr": "N/A"})

    return {
        "ips_e_score": score,
        "risk_category": risk_category,
        "scoring_details": details,
        "treatment_free_survival": {
            "2_year": tfs["2yr"],
            "5_year": tfs["5yr"]
        }
    }


async def main_async(patient_id: str):
    """Main async function to calculate IPS-E for a given patient."""
    # Fetch and parse patient data
    parsed = await fetch_and_parse_patient_data(patient_id)

    ighv_status = parsed["ighv_status"]
    lymphocyte_count = parsed["lymphocyte_count"]
    palpable_lymph_nodes = parsed["palpable_lymph_nodes"]

    # Calculate IPS-E
    result = calculate_ips_e(ighv_status, lymphocyte_count, palpable_lymph_nodes)

    # Output results
    print(f"\n{'='*60}")
    print(f"IPS-E Score for Patient {patient_id}")
    print(f"{'='*60}")
    print(f"\nInput Variables:")
    print(f"  IGHV Status:          {ighv_status}")
    if lymphocyte_count is not None:
        print(f"  Lymphocyte Count:     {lymphocyte_count} x10^9/L")
    else:
        print(f"  Lymphocyte Count:     Not available")
    print(f"  Palpable Lymph Nodes: {'Yes' if palpable_lymph_nodes else 'No'}")
    print(f"\nScoring Details:")
    for detail in result["scoring_details"]:
        print(f"  {detail}")
    print(f"\nResult:")
    print(f"  IPS-E Score:      {result['ips_e_score']}")
    print(f"  Risk Category:    {result['risk_category']}")
    print(f"  2-Year TFS:       {result['treatment_free_survival']['2_year']}")
    print(f"  5-Year TFS:       {result['treatment_free_survival']['5_year']}")
    print(f"{'='*60}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate IPS-E score for asymptomatic early-stage CLL"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))