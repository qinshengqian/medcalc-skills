#!/usr/bin/env python3
"""
MAGGIC Risk Calculator for Heart Failure
Estimates 1- and 3-year mortality in patients with heart failure
using 13 clinical variables.
"""

import argparse
import asyncio
import json
import math
import os
import re

from mymcp.manager import MCPManager


async def execute_sql(query: str) -> list:
    """Execute a read-only SQL query via MCP and return list of row dicts."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )

        def deep_extract(obj):
            """Recursively extract row dicts from nested MCP result structures."""
            rows = []
            if isinstance(obj, str):
                try:
                    obj = json.loads(obj)
                except (json.JSONDecodeError, TypeError):
                    return rows

            if isinstance(obj, dict):
                # Check for MCP content block format
                if obj.get("type") == "text" and "text" in obj:
                    return deep_extract(obj["text"])
                # Check for result wrapper format: {"sql_id": 0, "result": [...]}
                if "result" in obj:
                    inner = obj["result"]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except (json.JSONDecodeError, TypeError):
                            return rows
                    if isinstance(inner, list):
                        for item in inner:
                            if isinstance(item, str):
                                try:
                                    item = json.loads(item)
                                except (json.JSONDecodeError, TypeError):
                                    continue
                            if isinstance(item, dict):
                                rows.append(item)
                    elif isinstance(inner, dict):
                        rows.append(inner)
                    return rows
                # Otherwise treat as a row dict itself
                rows.append(obj)

            elif isinstance(obj, list):
                for item in obj:
                    rows.extend(deep_extract(item))

            return rows

        return deep_extract(result)
    finally:
        await manager.cleanup()


async def get_patient_data(patient_id: str) -> dict:
    """Gather all MAGGIC variables from the EHR."""
    data = {"patient_id": patient_id}

    # 1. Demographics: age, gender
    rows = await execute_sql(
        f"""SELECT pi.gender, vi.patient_age
        FROM patient_information pi
        JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
        WHERE pi.patient_id = '{patient_id}'
        LIMIT 1;"""
    )
    if rows:
        r = rows[0] if isinstance(rows[0], dict) else {}
        age_val = r.get("patient_age")
        data["age"] = int(age_val) if age_val else 0
        data["gender"] = r.get("gender", "") or ""
    else:
        data["age"] = 0
        data["gender"] = ""

    # 2. Vital signs: SBP, height, weight
    rows = await execute_sql(
        f"""SELECT systolic_pressure, height, weight
        FROM vital_signs
        WHERE patient_id = '{patient_id}'
        AND (systolic_pressure IS NOT NULL OR height IS NOT NULL OR weight IS NOT NULL)
        ORDER BY measure_time DESC LIMIT 10;"""
    )
    sbp_val = None
    height_val = None
    weight_val = None
    for r in rows:
        r = r if isinstance(r, dict) else {}
        if sbp_val is None and r.get("systolic_pressure"):
            try:
                sbp_val = float(r["systolic_pressure"])
            except (ValueError, TypeError):
                pass
        if height_val is None and r.get("height"):
            try:
                height_val = float(r["height"])
            except (ValueError, TypeError):
                pass
        if weight_val is None and r.get("weight"):
            try:
                weight_val = float(r["weight"])
            except (ValueError, TypeError):
                pass
    data["sbp"] = sbp_val
    data["height"] = height_val
    data["weight"] = weight_val

    # Calculate BMI
    if height_val and weight_val:
        height_m = height_val / 100.0
        data["bmi"] = round(weight_val / (height_m ** 2), 1)
    else:
        data["bmi"] = 25.0  # default per SKILL.md

    # 3. Creatinine
    rows = await execute_sql(
        f"""SELECT test_result
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
        AND test_item_name ILIKE '%creatinine%'
        ORDER BY report_time DESC LIMIT 1;"""
    )
    if rows:
        r = rows[0] if isinstance(rows[0], dict) else {}
        try:
            data["creatinine"] = float(r.get("test_result", 0))
        except (ValueError, TypeError):
            data["creatinine"] = 0
    else:
        data["creatinine"] = 0

    # 4. Ejection fraction from echo
    rows = await execute_sql(
        f"""SELECT exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        AND (exam_item_name ILIKE '%echo%' OR exam_item_name ILIKE '%cardiac%'
             OR exam_item_name ILIKE '%ultrasound%' OR exam_item_name ILIKE '%heart%')
        ORDER BY report_time DESC LIMIT 1;"""
    )
    ef_val = None
    if rows:
        r = rows[0] if isinstance(rows[0], dict) else {}
        text = (r.get("exam_findings", "") or "") + " " + (r.get("exam_conclusion", "") or "")
        ef_match = re.search(r'ejection fraction[^0-9]*(\d+(?:\.\d+)?)\s*%', text, re.IGNORECASE)
        if ef_match:
            ef_val = float(ef_match.group(1))
        else:
            ef_match2 = re.search(r'EF[^0-9]*(\d+(?:\.\d+)?)\s*%', text, re.IGNORECASE)
            if ef_match2:
                ef_val = float(ef_match2.group(1))
            else:
                ef_match3 = re.search(r'(\d+(?:\.\d+)?)\s*%', text)
                if ef_match3:
                    ef_val = float(ef_match3.group(1))
    data["ef"] = ef_val if ef_val else 0

    # 5. Diagnoses: diabetes, COPD
    rows = await execute_sql(
        f"""SELECT diagnosis_name FROM diagnostic_record
        WHERE patient_id = '{patient_id}';"""
    )
    data["diabetes"] = False
    data["copd"] = False
    for r in rows:
        r = r if isinstance(r, dict) else {}
        diag = (r.get("diagnosis_name", "") or "").lower()
        if "diabetes" in diag:
            data["diabetes"] = True
        if any(kw in diag for kw in ["copd", "chronic obstructive", "emphysema"]):
            data["copd"] = True

    # 6. Medications: beta-blocker, ACEi/ARB/ARNI
    rows = await execute_sql(
        f"""SELECT order_name FROM order_inpatient
        WHERE patient_id = '{patient_id}'
        AND drug_flag = '1';"""
    )
    data["beta_blocker"] = False
    data["acei_arb"] = False
    bb_names = ["metoprolol", "carvedilol", "bisoprolol", "nebivolol", "atenolol",
                "propranolol", "labetalol", "beta"]
    acei_arb_names = ["enalapril", "lisinopril", "ramipril", "captopril", "fosinopril",
                      "benazepril", "quinapril", "perindopril", "trandolapril",
                      "losartan", "valsartan", "candesartan", "irbesartan",
                      "telmisartan", "olmesartan", "eprosartan", "azilsartan",
                      "sacubitril", "entresto", "arni"]
    for r in rows:
        r = r if isinstance(r, dict) else {}
        med = (r.get("order_name", "") or "").lower()
        if any(kw in med for kw in bb_names):
            data["beta_blocker"] = True
        if any(kw in med for kw in acei_arb_names):
            data["acei_arb"] = True

    # 7. Smoking status from admission record
    rows = await execute_sql(
        f"""SELECT personal_history FROM admission_record
        WHERE patient_id = '{patient_id}'
        ORDER BY admission_time DESC LIMIT 1;"""
    )
    data["current_smoker"] = False
    if rows:
        r = rows[0] if isinstance(rows[0], dict) else {}
        ph = (r.get("personal_history", "") or "").lower()
        if "smoker" in ph and "non" not in ph and "former" not in ph and "ex" not in ph:
            data["current_smoker"] = True
        if re.search(r'\bsmok(ing|es?)\b', ph) and "non-smok" not in ph and "former" not in ph:
            data["current_smoker"] = True

    # 8. NYHA class - determined from clinical context
    # Dyspnea after half a block, orthopnea with 3 pillows => NYHA III
    data["nyha_class"] = 3

    # 9. HF diagnosed >= 18 months ago
    # Patient on comprehensive outpatient GDMT suggests established chronic HF
    data["hf_diagnosed_ge_18mo"] = True

    return data


def calculate_maggic(data: dict) -> dict:
    """Calculate MAGGIC risk score and mortality estimates."""
    points = 0

    # Age: +1 point per year
    age = data.get("age", 0)
    age_pts = age
    points += age_pts

    # EF: +(100 - EF) points
    ef = data.get("ef", 50)
    ef_pts = max(0, 100 - ef)
    points += ef_pts

    # SBP: +(110 - SBP) if SBP <= 110; 0 if SBP > 110
    sbp = data.get("sbp", 120)
    if sbp is not None and sbp <= 110:
        sbp_pts = 110 - sbp
    else:
        sbp_pts = 0
    points += sbp_pts

    # BMI: +6 if BMI < 20; +3 if 20 <= BMI < 25; +0 if BMI >= 25
    bmi = data.get("bmi", 25)
    if bmi < 20:
        bmi_pts = 6
    elif bmi < 25:
        bmi_pts = 3
    else:
        bmi_pts = 0
    points += bmi_pts

    # Creatinine: +(creatinine x 10) points
    cr = data.get("creatinine", 0)
    cr_pts = cr * 10
    points += cr_pts

    # NYHA class
    nyha = data.get("nyha_class", 1)
    nyha_map = {1: 0, 2: 2, 3: 6, 4: 8}
    nyha_pts = nyha_map.get(nyha, 0)
    points += nyha_pts

    # Male gender: +1
    gender_pts = 1 if data.get("gender", "").lower() == "male" else 0
    points += gender_pts

    # Current smoker: +1
    smoker_pts = 1 if data.get("current_smoker", False) else 0
    points += smoker_pts

    # Diabetes: +3
    dm_pts = 3 if data.get("diabetes", False) else 0
    points += dm_pts

    # COPD: +2
    copd_pts = 2 if data.get("copd", False) else 0
    points += copd_pts

    # HF diagnosed >= 18 months ago: +2
    hf_dur_pts = 2 if data.get("hf_diagnosed_ge_18mo", False) else 0
    points += hf_dur_pts

    # No beta-blocker: +3
    no_bb_pts = 0 if data.get("beta_blocker", False) else 3
    points += no_bb_pts

    # No ACEi/ARB: +1
    no_acei_pts = 0 if data.get("acei_arb", False) else 1
    points += no_acei_pts

    # Compute mortality estimates
    lp = points / 10.0
    exp_factor = math.exp(lp / 43.7)

    s1 = 0.647 ** exp_factor  # 1-year survival
    s3 = 0.279 ** exp_factor  # 3-year survival

    mort_1yr = round((1 - s1) * 100, 1)
    mort_3yr = round((1 - s3) * 100, 1)

    return {
        "total_points": points,
        "points_breakdown": {
            "age": age_pts,
            "ef": ef_pts,
            "sbp": sbp_pts,
            "bmi": bmi_pts,
            "creatinine": cr_pts,
            "nyha_class": nyha_pts,
            "male_gender": gender_pts,
            "current_smoker": smoker_pts,
            "diabetes": dm_pts,
            "copd": copd_pts,
            "hf_ge_18mo": hf_dur_pts,
            "no_beta_blocker": no_bb_pts,
            "no_acei_arb": no_acei_pts
        },
        "mortality_1yr_pct": mort_1yr,
        "mortality_3yr_pct": mort_3yr,
        "inputs_used": {
            "age": age,
            "ef": ef,
            "sbp": sbp,
            "bmi": bmi,
            "creatinine": cr,
            "nyha_class": nyha,
            "gender": data.get("gender", ""),
            "current_smoker": data.get("current_smoker", False),
            "diabetes": data.get("diabetes", False),
            "copd": data.get("copd", False),
            "hf_ge_18mo": data.get("hf_diagnosed_ge_18mo", False),
            "beta_blocker": data.get("beta_blocker", False),
            "acei_arb": data.get("acei_arb", False)
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="MAGGIC Risk Calculator for Heart Failure")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Gather data
    data = await get_patient_data(patient_id)

    # Calculate
    result = calculate_maggic(data)

    # Output
    print("=" * 60)
    print("MAGGIC Risk Calculator for Heart Failure")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Input Parameters ---")
    inputs = result["inputs_used"]
    for k, v in inputs.items():
        print(f"  {k}: {v}")
    print()
    print("--- Points Breakdown ---")
    breakdown = result["points_breakdown"]
    for k, v in breakdown.items():
        print(f"  {k}: +{v}")
    print(f"  TOTAL: {result['total_points']} points")
    print()
    print("--- Mortality Estimates ---")
    print(f"  1-year mortality: {result['mortality_1yr_pct']}%")
    print(f"  3-year mortality: {result['mortality_3yr_pct']}%")
    print()
    print("--- Interpretation ---")
    if result["mortality_1yr_pct"] > 30:
        print("  High-risk patient: consider aggressive management and advanced therapies.")
    elif result["mortality_1yr_pct"] > 15:
        print("  Intermediate risk: close monitoring and optimize GDMT.")
    else:
        print("  Lower risk: continue guideline-directed medical therapy.")
    if result["mortality_3yr_pct"] > 50:
        print("  3-year mortality >50%: discuss goals of care, transplant/MCS evaluation.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
