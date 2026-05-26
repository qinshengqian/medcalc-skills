#!/usr/bin/env python3
"""
BALL Score for Relapsed/Refractory CLL Calculator

Evaluates prognosis of patients with relapsed/refractory chronic lymphocytic
leukemia (R/R-CLL) on targeted therapies using the BALL score:
  B - Beta-2 microglobulin >= 5 mg/L
  A - Anemia (Hgb <12 g/dL men; <11 g/dL women)
  L - LDH > upper limit of normal
  L - Last therapy initiation < 24 months

References:
  Soumerai JD, et al. Blood Adv. 2019;3(21):3220-3227.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant lab and demographic data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient demographics
        gender_query = f"""
        SELECT gender FROM patient_information WHERE patient_id = '{patient_id}'
        """
        gender_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": gender_query}
        )

        # Parse gender result
        # MCP executor returns: [{"sql_id": 0, "result": [{"gender": "Male"}]}]
        gender = None
        def unwrap_mcp_result(raw_result):
            """Unwrap the MCP executor result format."""
            if isinstance(raw_result, str):
                try:
                    raw_result = json.loads(raw_result)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(raw_result, list) and len(raw_result) > 0:
                first = raw_result[0]
                if isinstance(first, dict) and "result" in first:
                    return first["result"]
                return raw_result
            return []

        gender_rows = unwrap_mcp_result(gender_result)
        if isinstance(gender_rows, list) and len(gender_rows) > 0:
            first = gender_rows[0]
            if isinstance(first, dict):
                gender = first.get("gender")

        # Query laboratory results for BALL score components
        lab_query = f"""
        SELECT test_item_name, test_result, unit, normal_low, normal_high, reference_range
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
        ORDER BY report_time DESC
        """
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": lab_query}
        )

        # Parse lab results
        b2m = None
        b2m_unit = None
        hemoglobin = None
        hgb_unit = None
        ldh = None
        ldh_unit = None
        ldh_uln = None

        lab_rows = unwrap_mcp_result(lab_result)

        for row in lab_rows:
            if not isinstance(row, dict):
                continue

            test_name = (row.get("test_item_name") or "").lower()
            test_result_str = str(row.get("test_result", "")).strip()
            unit = row.get("unit", "")
            normal_high = row.get("normal_high")

            # Beta-2 Microglobulin
            if any(kw in test_name for kw in ["beta-2", "beta 2", "b2m", "\u03b22", "\u03b2-2"]):
                try:
                    b2m = float(test_result_str)
                    b2m_unit = unit
                except (ValueError, TypeError):
                    pass

            # Hemoglobin
            elif "hemoglobin" in test_name:
                try:
                    hemoglobin = float(test_result_str)
                    hgb_unit = unit
                except (ValueError, TypeError):
                    pass

            # LDH
            elif "lactate dehydrogenase" in test_name or ("ldh" in test_name and "hemoglobin" not in test_name):
                try:
                    ldh = float(test_result_str)
                    ldh_unit = unit
                    if normal_high is not None:
                        ldh_uln = float(normal_high)
                except (ValueError, TypeError):
                    pass

        return {
            "gender": gender,
            "beta_2_microglobulin": b2m,
            "b2m_unit": b2m_unit,
            "hemoglobin": hemoglobin,
            "hgb_unit": hgb_unit,
            "ldh": ldh,
            "ldh_unit": ldh_unit,
            "ldh_uln": ldh_uln
        }

    finally:
        await manager.cleanup()


def calculate_ball_score(
    beta_2_microglobulin: float = None,
    hemoglobin: float = None,
    gender: str = None,
    ldh: float = None,
    ldh_uln: float = None,
    last_therapy_months: float = None
) -> dict:
    """
    Calculate the BALL Score for Relapsed/Refractory CLL.

    Parameters:
        beta_2_microglobulin: Serum B2M level in mg/L
        hemoglobin: Hemoglobin in g/dL
        gender: 'Male' or 'Female'
        ldh: LDH value in U/L
        ldh_uln: Upper limit of normal for LDH in U/L
        last_therapy_months: Time from initiation of last therapy in months
                             (None = unknown, treated as >= 24 months)

    Returns:
        Dictionary with score, risk group, 24-month OS, and component details
    """
    score = 0
    components = {}

    # B - Beta-2 microglobulin >= 5 mg/L
    b2m_point = 0
    if beta_2_microglobulin is not None:
        if beta_2_microglobulin >= 5:
            b2m_point = 1
    components["B2M >= 5 mg/L"] = {
        "value": f"{beta_2_microglobulin} mg/L" if beta_2_microglobulin is not None else "Not available",
        "points": b2m_point,
        "met": b2m_point == 1
    }
    score += b2m_point

    # A - Anemia: Hgb <12 g/dL for men, <11 g/dL for women
    anemia_point = 0
    if hemoglobin is not None and gender is not None:
        if gender.lower() == "male" and hemoglobin < 12:
            anemia_point = 1
        elif gender.lower() == "female" and hemoglobin < 11:
            anemia_point = 1
    components["Anemia"] = {
        "value": f"{hemoglobin} g/dL ({gender})" if hemoglobin is not None else "Not available",
        "points": anemia_point,
        "met": anemia_point == 1
    }
    score += anemia_point

    # L - LDH > upper limit of normal
    ldh_point = 0
    if ldh is not None and ldh_uln is not None:
        if ldh > ldh_uln:
            ldh_point = 1
    components["LDH > ULN"] = {
        "value": f"{ldh} U/L (ULN: {ldh_uln})" if ldh is not None else "Not available",
        "points": ldh_point,
        "met": ldh_point == 1
    }
    score += ldh_point

    # L - Last therapy < 24 months
    therapy_point = 0
    if last_therapy_months is not None and last_therapy_months < 24:
        therapy_point = 1
    components["Last therapy < 24 months"] = {
        "value": f"{last_therapy_months} months" if last_therapy_months is not None else "Not documented (assumed >= 24)",
        "points": therapy_point,
        "met": therapy_point == 1
    }
    score += therapy_point

    # Risk stratification
    if score <= 1:
        risk_group = "Low risk"
        survival_24mo = "89.7%"
    elif score <= 3:
        risk_group = "Intermediate risk"
        survival_24mo = "63.5%"
    else:
        risk_group = "High risk"
        survival_24mo = "23.0%"

    return {
        "ball_score": score,
        "risk_group": risk_group,
        "survival_24mo": survival_24mo,
        "components": components
    }


async def main_async(patient_id: str):
    """Main async function to fetch data and calculate BALL score."""
    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Extract values
    gender = data.get("gender")
    b2m = data.get("beta_2_microglobulin")
    hemoglobin = data.get("hemoglobin")
    ldh = data.get("ldh")
    ldh_uln = data.get("ldh_uln")

    # Calculate BALL Score
    # Note: last_therapy_months is not typically available in standard lab data;
    # it should be determined from treatment history. Default to None (assumed >= 24 months).
    result = calculate_ball_score(
        beta_2_microglobulin=b2m,
        hemoglobin=hemoglobin,
        gender=gender,
        ldh=ldh,
        ldh_uln=ldh_uln,
        last_therapy_months=None
    )

    # Print results
    print(f"\n{'='*60}")
    print(f"BALL Score for Relapsed/Refractory CLL")
    print(f"Patient ID: {patient_id}")
    print(f"{'='*60}")
    print(f"\nComponent Breakdown:")
    for component, details in result["components"].items():
        status = "\u2713" if details["met"] else "\u2717"
        print(f"  {status} {component}: {details['value']} -> {details['points']} point(s)")
    print(f"\nResults:")
    print(f"  BALL Score: {result['ball_score']}")
    print(f"  Risk Group: {result['risk_group']}")
    print(f"  24-Month Overall Survival: {result['survival_24mo']}")
    print(f"\n{'='*60}")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate BALL Score for Relapsed/Refractory CLL"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient identifier (e.g., P000637_13b18b17)"
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
    return result


if __name__ == "__main__":
    main()