#!/usr/bin/env python3
"""
VACS Index (Veterans Aging Cohort Study) Calculator

Calculates the VACS Index score for predicting all-cause mortality
in HIV-infected individuals based on age, CD4 count, HIV-1 RNA,
hemoglobin, FIB-4, eGFR, and HCV co-infection status.

Reference: Justice AC et al. J Acquir Immune Defic Syndr. 2013;62(2):149-163.
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result_str):
    """Parse MCP SQL result, handling various response formats."""
    data = json.loads(result_str)
    # If it's a list, return directly
    if isinstance(data, list):
        return data
    # If it's a dict with 'result' key
    if isinstance(data, dict):
        if 'result' in data:
            return data['result']
        # Maybe it's a single-row result as a dict
        return [data]
    return []


def extract_field(row, *keys):
    """Try multiple possible key names for a field."""
    for key in keys:
        if key in row:
            return row[key]
    return None


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for all required VACS Index components."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics (age, gender) from visit_inpatient
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT v.patient_age, v.gender
            FROM visit_inpatient v
            WHERE v.patient_id = '{patient_id}' AND v.is_valid = true
            ORDER BY v.admission_time DESC
            LIMIT 1
            """
        }
    )

    demo_rows = parse_mcp_result(demo_result)
    if not demo_rows:
        await manager.cleanup()
        raise ValueError(f"No demographic data found for patient {patient_id}")

    row = demo_rows[0]
    age_raw = extract_field(row, "patient_age", "age")
    gender_raw = extract_field(row, "gender", "sex")

    age = int(float(age_raw)) if age_raw is not None else None
    gender = str(gender_raw) if gender_raw is not None else None

    # Get lab values from laboratory_result
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )

    lab_rows = parse_mcp_result(lab_result)
    lab_values = {}
    for row in lab_rows:
        test_name = extract_field(row, "test_item_name", "test_name", "name")
        test_val = extract_field(row, "test_result", "result", "value")
        if test_name and test_name not in lab_values:
            lab_values[test_name] = test_val

    await manager.cleanup()

    # Parse lab values with safe conversion
    def safe_float(val, default=None):
        try:
            return float(val)
        except (ValueError, TypeError):
            return default

    def safe_int(val, default=None):
        try:
            return int(float(val))
        except (ValueError, TypeError):
            return default

    return {
        "age": age,
        "gender": gender,
        "cd4_count": safe_int(lab_values.get("CD4 T-cell Count"), 0),
        "hiv_rna": safe_int(lab_values.get("HIV-1 RNA"), 0),
        "hemoglobin": safe_float(lab_values.get("Hemoglobin"), 0),
        "platelets": safe_int(lab_values.get("Platelet Count"), 0),
        "ast": safe_float(lab_values.get("AST"), 0),
        "alt": safe_float(lab_values.get("ALT"), 0),
        "creatinine": safe_float(lab_values.get("Creatinine"), 0),
        "hcv_status": lab_values.get("Hepatitis C Antibody", "Unknown"),
    }


def calculate_fib4(age: float, ast: float, platelets: float, alt: float) -> float:
    """
    Calculate FIB-4 index.
    FIB-4 = (Age x AST) / (Platelets x sqrt(ALT))

    Note: Platelets in 10^9/L as stored in the database.
    """
    if platelets <= 0 or alt <= 0:
        return 0.0
    return (age * ast) / (platelets * math.sqrt(alt))


def calculate_egfr(creatinine: float, age: float, gender: str, is_black: bool = False) -> float:
    """
    Calculate eGFR using the MDRD formula as specified in the VACS Index paper.
    eGFR = 186.3 x (Creatinine)^-1.154 x (Age)^-0.203 x (0.742 if female) x (1.21 if Black)
    """
    if creatinine <= 0 or age <= 0:
        return 0.0
    egfr = 186.3 * (creatinine ** -1.154) * (age ** -0.203)
    if gender and gender.lower() == "female":
        egfr *= 0.742
    if is_black:
        egfr *= 1.21
    return egfr


def score_age(age: int) -> int:
    """Score age component per VACS Index."""
    if age < 50:
        return 0
    elif age <= 64:
        return 12
    else:
        return 27


def score_cd4(cd4: int) -> int:
    """Score CD4 count component per VACS Index."""
    if cd4 >= 500:
        return 0
    elif cd4 >= 350:
        return 6
    elif cd4 >= 200:
        return 6
    elif cd4 >= 100:
        return 10
    elif cd4 >= 50:
        return 28
    else:
        return 29


def score_hiv_rna(rna: int) -> int:
    """Score HIV-1 RNA component per VACS Index."""
    if rna < 500:
        return 0
    elif rna < 100000:
        return 7
    else:
        return 14


def score_hemoglobin(hgb: float) -> int:
    """Score hemoglobin component per VACS Index."""
    if hgb >= 14:
        return 0
    elif hgb >= 12:
        return 10
    elif hgb >= 10:
        return 22
    else:
        return 38


def score_fib4(fib4: float) -> int:
    """Score FIB-4 component per VACS Index."""
    if fib4 < 1.45:
        return 0
    elif fib4 <= 3.25:
        return 6
    else:
        return 25


def score_egfr(egfr: float) -> int:
    """Score eGFR component per VACS Index."""
    if egfr >= 60:
        return 0
    elif egfr >= 45:
        return 6
    elif egfr >= 30:
        return 8
    else:
        return 26


def score_hcv(hcv_status: str) -> int:
    """Score HCV co-infection component per VACS Index."""
    if hcv_status and hcv_status.lower() in ["positive", "pos", "reactive", "yes"]:
        return 5
    return 0


def interpret_vacs_score(score: int) -> str:
    """Provide risk interpretation based on VACS Index score."""
    if score <= 15:
        return "Low risk (~2-5% 5-year mortality)"
    elif score <= 30:
        return "Low-moderate risk (~5-10% 5-year mortality)"
    elif score <= 45:
        return "Moderate risk (~10-20% 5-year mortality)"
    elif score <= 60:
        return "High-moderate risk (~20-40% 5-year mortality)"
    else:
        return "High risk (>40% 5-year mortality)"


def calculate_vacs_index(data: dict) -> dict:
    """
    Calculate the complete VACS Index score and all intermediate values.
    """
    age = data["age"]
    gender = data["gender"]
    cd4 = data["cd4_count"]
    hiv_rna = data["hiv_rna"]
    hgb = data["hemoglobin"]
    platelets = data["platelets"]
    ast = data["ast"]
    alt = data["alt"]
    creatinine = data["creatinine"]
    hcv_status = data["hcv_status"]

    # Calculate intermediate values
    fib4 = calculate_fib4(age, ast, platelets, alt)
    egfr = calculate_egfr(creatinine, age, gender, is_black=False)

    # Score each component
    age_pts = score_age(age)
    cd4_pts = score_cd4(cd4)
    rna_pts = score_hiv_rna(hiv_rna)
    hgb_pts = score_hemoglobin(hgb)
    fib4_pts = score_fib4(fib4)
    egfr_pts = score_egfr(egfr)
    hcv_pts = score_hcv(hcv_status)

    # Calculate total score
    total_score = age_pts + cd4_pts + rna_pts + hgb_pts + fib4_pts + egfr_pts + hcv_pts

    # Interpret
    interpretation = interpret_vacs_score(total_score)

    return {
        "patient_id": data.get("patient_id", "Unknown"),
        "inputs": {
            "age": age,
            "gender": gender,
            "cd4_count": cd4,
            "hiv_rna": hiv_rna,
            "hemoglobin": hgb,
            "platelets": platelets,
            "ast": ast,
            "alt": alt,
            "creatinine": creatinine,
            "hcv_status": hcv_status,
        },
        "intermediate_calculations": {
            "fib4": round(fib4, 2),
            "egfr_mdrd": round(egfr, 1),
        },
        "component_scores": {
            "age": {"value": age, "points": age_pts, "category": "<50" if age < 50 else ("50-64" if age <= 64 else ">=65")},
            "cd4_count": {"value": cd4, "points": cd4_pts, "category": "<50" if cd4 < 50 else ("50-99" if cd4 < 100 else ("100-199" if cd4 < 200 else ("200-349" if cd4 < 350 else ("350-499" if cd4 < 500 else ">=500"))))},
            "hiv_rna": {"value": hiv_rna, "points": rna_pts, "category": ">=100000" if hiv_rna >= 100000 else ("500-99999" if hiv_rna >= 500 else "<500")},
            "hemoglobin": {"value": hgb, "points": hgb_pts, "category": "<10" if hgb < 10 else ("10-11.9" if hgb < 12 else ("12-13.9" if hgb < 14 else ">=14"))},
            "fib4": {"value": round(fib4, 2), "points": fib4_pts, "category": ">3.25" if fib4 > 3.25 else ("1.45-3.25" if fib4 >= 1.45 else "<1.45")},
            "egfr": {"value": round(egfr, 1), "points": egfr_pts, "category": "<30" if egfr < 30 else ("30-44.9" if egfr < 45 else ("45-59.9" if egfr < 60 else ">=60"))},
            "hcv_coinfection": {"value": hcv_status, "points": hcv_pts, "category": "Positive" if hcv_pts > 0 else "Negative"},
        },
        "vacs_score": total_score,
        "interpretation": interpretation,
    }


async def main_async():
    parser = argparse.ArgumentParser(description="VACS Index Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data from EHR
    data = await get_patient_data(patient_id)
    data["patient_id"] = patient_id

    # Calculate VACS Index
    result = calculate_vacs_index(data)

    # Output results
    print(json.dumps(result, indent=2))


def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
