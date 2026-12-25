#!/usr/bin/env python3
"""
BALL Score for Relapsed/Refractory CLL
Evaluates prognosis of patients with relapsed/refractory chronic lymphocytic
leukemia (R/R-CLL) on targeted therapies.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def _unwrap_mcp_result(raw_result) -> list:
    """Parse MCP SQL executor response and return the list of row dicts."""
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    # Structure: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0].get("result", parsed[0])
        if isinstance(inner, list):
            return inner
    return parsed if isinstance(parsed, list) else [parsed]


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch required lab and demographic data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT patient_id, gender FROM patient_information WHERE patient_id = '"
                     + patient_id + "'"
        },
    )
    demographics = _unwrap_mcp_result(demo_result)

    # Fetch laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT test_item_name, test_result, unit, normal_low, normal_high, "
                     "reference_range, abnormal_flag FROM laboratory_result "
                     "WHERE patient_id = '" + patient_id + "' AND is_valid IS NOT FALSE"
        },
    )
    labs = _unwrap_mcp_result(lab_result)

    await manager.cleanup()

    return {"demographics": demographics, "labs": labs}


def parse_lab_value(test_result: str) -> float | None:
    """Extract the leading numeric value from a test result string."""
    if not test_result:
        return None
    num_str = ""
    for ch in test_result.strip():
        if ch.isdigit() or ch == "." or (ch == "-" and not num_str):
            num_str += ch
        elif num_str:
            break
    return float(num_str) if num_str else None


def extract_lab_values(labs: list, demographics: list) -> dict:
    """Parse lab rows into structured values needed for BALL score."""
    extracted = {
        "beta_2_microglobulin": None,
        "hemoglobin": None,
        "ldh": None,
        "ldh_uln": None,
        "gender": None,
        "last_therapy_months": 999,  # Default: no prior therapy or unknown
    }

    # Gender from demographics
    if demographics:
        first_row = demographics[0] if isinstance(demographics, list) and len(demographics) > 0 else demographics
        if isinstance(first_row, dict):
            extracted["gender"] = first_row.get("gender")

    # Parse lab rows
    for row in labs:
        if isinstance(row, dict):
            item_name = row.get("test_item_name", "") or ""
            test_result_str = row.get("test_result", "") or ""
            normal_high = row.get("normal_high")
        else:
            continue

        item_lower = item_name.lower()

        if "beta-2 microglobulin" in item_lower or "beta 2 microglobulin" in item_lower or "b2m" in item_lower or "β2" in item_name:
            val = parse_lab_value(test_result_str)
            if val is not None:
                extracted["beta_2_microglobulin"] = val

        elif "hemoglobin" in item_lower or "hgb" in item_lower or "hb " in item_lower:
            val = parse_lab_value(test_result_str)
            if val is not None:
                extracted["hemoglobin"] = val

        elif "lactate dehydrogenase" in item_lower or "ldh" in item_lower:
            val = parse_lab_value(test_result_str)
            if val is not None:
                extracted["ldh"] = val
            if normal_high is not None:
                try:
                    extracted["ldh_uln"] = float(normal_high)
                except (ValueError, TypeError):
                    pass

    return extracted


def calculate_ball_score(
    beta_2_microglobulin: float | None,
    hemoglobin: float | None,
    gender: str | None,
    ldh: float | None,
    ldh_uln: float | None,
    last_therapy_months: float = 999,
) -> dict:
    """
    Calculate BALL Score for Relapsed/Refractory CLL.

    Components (each worth 1 point):
      B - Beta-2 microglobulin >= 5 mg/L
      A - Anemia: Hgb < 12 g/dL (men) or < 11 g/dL (women)
      L - LDH > upper limit of normal
      L - Last therapy < 24 months from initiation
    """
    score = 0
    details = {}

    # B - Beta-2 microglobulin
    if beta_2_microglobulin is not None:
        b2m_point = 1 if beta_2_microglobulin >= 5 else 0
        score += b2m_point
        details["B2M"] = {
            "value": beta_2_microglobulin,
            "threshold": ">=5 mg/L",
            "points": b2m_point,
        }
    else:
        details["B2M"] = {"value": None, "threshold": ">=5 mg/L", "points": "N/A"}

    # A - Anemia
    if hemoglobin is not None and gender is not None:
        hgb_threshold = 12 if gender.lower() == "male" else 11
        anemia_point = 1 if hemoglobin < hgb_threshold else 0
        score += anemia_point
        details["Anemia"] = {
            "value": hemoglobin,
            "threshold": f"<{hgb_threshold} g/dL ({gender})",
            "points": anemia_point,
        }
    else:
        details["Anemia"] = {"value": None, "threshold": "<12 (M)/<11 (F) g/dL", "points": "N/A"}

    # L - LDH
    if ldh is not None and ldh_uln is not None:
        ldh_point = 1 if ldh > ldh_uln else 0
        score += ldh_point
        details["LDH"] = {
            "value": ldh,
            "uln": ldh_uln,
            "threshold": ">ULN",
            "points": ldh_point,
        }
    else:
        details["LDH"] = {"value": None, "uln": None, "threshold": ">ULN", "points": "N/A"}

    # L - Last therapy
    last_therapy_point = 1 if last_therapy_months < 24 else 0
    score += last_therapy_point
    details["Last_Therapy"] = {
        "value": last_therapy_months,
        "threshold": "<24 months",
        "points": last_therapy_point,
    }

    # Risk stratification
    if score <= 1:
        risk_group = "Low risk"
        survival_24mo = "~89.7%"
    elif score <= 3:
        risk_group = "Intermediate risk"
        survival_24mo = "~63.5%"
    else:
        risk_group = "High risk"
        survival_24mo = "~23.0%"

    return {
        "ball_score": score,
        "risk_group": risk_group,
        "survival_24mo": survival_24mo,
        "component_details": details,
    }


async def main(patient_id: str, last_therapy_months: float = None):
    """Main entry point."""
    data = await fetch_patient_data(patient_id)

    demographics = data.get("demographics", [])
    labs = data.get("labs", [])

    # Parse raw data
    extracted = extract_lab_values(labs, demographics)

    # Calculate BALL score
    ltm = last_therapy_months if last_therapy_months is not None else extracted["last_therapy_months"]
    result = calculate_ball_score(
        beta_2_microglobulin=extracted["beta_2_microglobulin"],
        hemoglobin=extracted["hemoglobin"],
        gender=extracted["gender"],
        ldh=extracted["ldh"],
        ldh_uln=extracted["ldh_uln"],
        last_therapy_months=ltm,
    )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BALL Score for Relapsed/Refractory CLL")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--last_therapy_months", type=float, default=None,
                        help="Time from initiation of last therapy in months (default: unknown/none)")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id, args.last_therapy_months))
