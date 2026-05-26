#!/usr/bin/env python3
"""
Rai Staging System for Chronic Lymphocytic Leukemia (CLL)

Stages CLL based on lymphocytosis, lymphadenopathy, hepatosplenomegaly,
anemia (Hb <11 g/dL), and thrombocytopenia (platelets <100 x10^9/L).
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def unwrap_mcp_result(raw_result):
    """Unwrap MCP result data following the standard pattern.
    
    Handles cases where data is:
    - A JSON string
    - A list of dicts possibly containing a 'result' key
    """
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result

    if isinstance(data, list) and len(data) > 0:
        rows = data
        if isinstance(data[0], dict) and "result" in data[0]:
            inner = data[0]["result"]
            rows = json.loads(inner) if isinstance(inner, str) else inner
        return rows
    
    return data if isinstance(data, list) else []


def parse_lab_results(lab_rows: list) -> dict:
    """Parse laboratory results to extract hemoglobin, platelets, lymphocytes."""
    labs = {"hemoglobin": None, "platelets": None, "lymphocytes": None}

    for row in lab_rows:
        item_name = row.get("test_item_name", "").lower()
        test_result = row.get("test_result", "")

        if "hemoglobin" in item_name:
            try:
                labs["hemoglobin"] = float(test_result)
            except (ValueError, TypeError):
                pass
        elif "platelet" in item_name:
            try:
                # Try to extract numeric value
                val = re.search(r'[\d.]+', str(test_result))
                if val:
                    labs["platelets"] = float(val.group())
                elif "normal" in str(test_result).lower() or "within" in str(test_result).lower():
                    labs["platelets"] = 150.0  # Normal range, above 100 threshold
            except (ValueError, TypeError):
                if "normal" in str(test_result).lower() or "within" in str(test_result).lower():
                    labs["platelets"] = 150.0
        elif "lymphocyte" in item_name:
            try:
                labs["lymphocytes"] = float(test_result)
            except (ValueError, TypeError):
                pass

    return labs


def parse_physical_exam(exam_rows: list) -> dict:
    """Parse physical examination findings for lymphadenopathy and hepatosplenomegaly."""
    findings = {"lymphadenopathy": False, "hepatosplenomegaly": False}

    for row in exam_rows:
        phys_exam = str(row.get("physical_examination", "")).lower()
        adm_diag = str(row.get("admission_diagnosis", "")).lower()

        combined = phys_exam + " " + adm_diag

        # Check for lymphadenopathy
        if any(kw in combined for kw in ["lymphadenopathy", "lymph node", "lymphadenomegaly", "node enlargement"]):
            findings["lymphadenopathy"] = True

        # Check for hepatosplenomegaly / hepatomegaly / splenomegaly
        if any(kw in combined for kw in ["hepatomegaly", "splenomegaly", "hepatosplenomegaly"]):
            findings["hepatosplenomegaly"] = True

        # Explicitly check for "no hepatosplenomegaly"
        if "no hepatosplenomegaly" in combined:
            findings["hepatosplenomegaly"] = False

    return findings


def calculate_rai_stage(
    lymphocytosis: bool,
    lymphadenopathy: bool,
    hepatosplenomegaly: bool,
    hemoglobin: float,
    platelets: float,
) -> dict:
    """
    Calculate Rai stage based on clinical and laboratory parameters.

    Rai Staging:
    - Stage 0: Lymphocytosis only
    - Stage I: Lymphocytosis + lymphadenopathy
    - Stage II: Lymphocytosis + hepatosplenomegaly (± lymphadenopathy)
    - Stage III: Lymphocytosis + anemia (Hb <11 g/dL) (± lymphadenopathy ± hepatosplenomegaly)
    - Stage IV: Lymphocytosis + thrombocytopenia (platelets <100 x10^9/L) (± lymphadenopathy ± hepatosplenomegaly)
    """
    if not lymphocytosis:
        return {
            "error": "No lymphocytosis detected; Rai staging not applicable."
        }

    # Check from highest stage to lowest (stages are hierarchical)
    # Stage IV: thrombocytopenia (takes precedence as most advanced)
    if platelets is not None and platelets < 100:
        stage = "IV"
        risk = "High"
        criteria = "Lymphocytosis + thrombocytopenia"
    # Stage III: anemia
    elif hemoglobin is not None and hemoglobin < 11:
        stage = "III"
        risk = "High"
        criteria = "Lymphocytosis + anemia (Hb < 11 g/dL)"
    # Stage II: hepatosplenomegaly
    elif hepatosplenomegaly:
        stage = "II"
        risk = "Intermediate"
        criteria = "Lymphocytosis + hepatosplenomegaly"
    # Stage I: lymphadenopathy
    elif lymphadenopathy:
        stage = "I"
        risk = "Intermediate"
        criteria = "Lymphocytosis + lymphadenopathy"
    # Stage 0: lymphocytosis only
    else:
        stage = "0"
        risk = "Low"
        criteria = "Lymphocytosis only"

    return {
        "rai_stage": stage,
        "risk_category": risk,
        "criteria_met": criteria,
        "parameters": {
            "lymphocytosis": lymphocytosis,
            "lymphadenopathy": lymphadenopathy,
            "hepatosplenomegaly": hepatosplenomegaly,
            "hemoglobin_g_dL": hemoglobin,
            "hemoglobin_below_11": hemoglobin is not None and hemoglobin < 11,
            "platelets_10e9_L": platelets,
            "platelets_below_100": platelets is not None and platelets < 100,
        },
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Rai Staging System for Chronic Lymphocytic Leukemia (CLL)"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get physical exam findings for lymphadenopathy and hepatosplenomegaly
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT physical_examination, admission_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
                ORDER BY admission_time DESC LIMIT 5
                """
            },
        )

        # Get lab values
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
                AND (test_item_name ILIKE '%hemoglobin%'
                     OR test_item_name ILIKE '%platelet%'
                     OR test_item_name ILIKE '%lymphocyte%')
                ORDER BY report_time DESC LIMIT 20
                """
            },
        )

        # Unwrap and parse results
        exam_rows = unwrap_mcp_result(exam_result)
        lab_rows = unwrap_mcp_result(lab_result)

        # Parse lab results
        labs = parse_lab_results(lab_rows)

        # Parse physical exam
        exam_findings = parse_physical_exam(exam_rows)

        # Determine lymphocytosis (ALC > 5 x10^9/L)
        lymphocytosis = labs["lymphocytes"] is not None and labs["lymphocytes"] > 5.0

        # Calculate Rai stage
        result = calculate_rai_stage(
            lymphocytosis=lymphocytosis,
            lymphadenopathy=exam_findings["lymphadenopathy"],
            hepatosplenomegaly=exam_findings["hepatosplenomegaly"],
            hemoglobin=labs["hemoglobin"],
            platelets=labs["platelets"],
        )

        # Add patient context
        result["patient_id"] = patient_id

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())