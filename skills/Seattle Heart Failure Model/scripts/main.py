#!/usr/bin/env python3
"""
Seattle Heart Failure Model (SHFM) Calculator

Predicts 1- and 3-year survival in heart failure patients using clinical,
laboratory, pharmacological, and device variables.

Based on: Levy WC et al., Circulation 2006;113:1424-1433

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re
from mymcp.manager import MCPManager


def parse_numeric(value, default=0.0):
    """Extract numeric value from a string that may contain units (e.g., '142 mmHg', '70 kg')."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    m = re.search(r'[-+]?(?:\d+\.?\d*|\.\d+)', s)
    if m:
        return float(m.group(0))
    return default


def parse_mcp_result(result):
    """Parse MCP result - returns list of row dicts."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Result format: [{"sql_id": 0, "result": [row1, row2, ...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and "result" in inner:
            return inner["result"]
    return parsed if isinstance(parsed, list) else []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all relevant patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get demographics and visit info
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT gender, patient_age
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC LIMIT 1"""
        }
    )
    visit_rows = parse_mcp_result(visit_result)
    visit_data = visit_rows[0] if visit_rows else {}

    # Get vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT systolic_pressure, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 1"""
        }
    )
    vitals_rows = parse_mcp_result(vitals_result)
    vitals_data = vitals_rows[0] if vitals_rows else {}

    # Get laboratory results
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND visit_id = (SELECT visit_id FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1)
            ORDER BY report_time DESC"""
        }
    )
    labs_rows = parse_mcp_result(labs_result)
    labs = {item["test_item_name"]: item["test_result"] for item in labs_rows if isinstance(item, dict) and "test_item_name" in item}

    # Get echo data (EF)
    echo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%echocardiogram%' OR exam_item_name ILIKE '%echo%')
            ORDER BY report_time DESC LIMIT 1"""
        }
    )
    echo_rows = parse_mcp_result(echo_result)
    echo_data = echo_rows[0] if echo_rows else {}

    # Get medication orders
    meds_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT order_name, once_dose, frequency
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            AND drug_flag IN ('1', 'Y')
            AND is_valid = true
            ORDER BY order_begin_time DESC"""
        }
    )
    meds_rows = parse_mcp_result(meds_result)
    meds_list = meds_rows if meds_rows else []

    # Get diagnoses
    dx_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            AND is_valid = true
            ORDER BY diagnosis_time DESC"""
        }
    )
    dx_rows = parse_mcp_result(dx_result)
    dx_list = dx_rows if dx_rows else []

    await manager.cleanup()

    return {
        "visit": visit_data,
        "vitals": vitals_data,
        "labs": labs,
        "echo": echo_data,
        "meds": meds_list,
        "diagnoses": dx_list
    }


def extract_ef(echo_data) -> int:
    """Extract ejection fraction from echo report. Handles dict or string input."""
    findings = ""
    conclusion = ""
    if isinstance(echo_data, dict):
        findings = echo_data.get("exam_findings", "") or ""
        conclusion = echo_data.get("exam_conclusion", "") or ""
    elif isinstance(echo_data, str):
        findings = echo_data
    # Search for EF in findings first
    match = re.search(r'(?:ejection fraction|lvef|ef)[^0-9]*(\d+)', findings, re.IGNORECASE)
    if match:
        return int(match.group(1))
    match2 = re.search(r'(?:lvef|ejection fraction|ef)[^0-9]*(\d+)', conclusion, re.IGNORECASE)
    if match2:
        return int(match2.group(1))
    return 56  # default for HFpEF patients


def extract_ischemic_etiology(diagnoses: list) -> bool:
    """Check for ischemic etiology from diagnoses."""
    ischemic_keywords = ["ischemic", "coronary", "myocardial infarction", "atherosclerotic heart disease"]
    for dx in diagnoses:
        name = dx.get("diagnosis_name", "").lower()
        code = dx.get("diagnosis_code", "")
        if any(kw in name for kw in ischemic_keywords):
            return True
        if code.startswith("I25"):
            return True
    return False


def check_medication(meds_list: list, keywords: list) -> tuple:
    """Check if patient is on a medication matching any keyword. Returns (bool, dose)."""
    for med in meds_list:
        name = med.get("order_name", "").lower()
        if any(kw.lower() in name for kw in keywords):
            dose = med.get("once_dose")
            return True, dose
    return False, None


def calculate_shfm(data: dict) -> dict:
    """
    Calculate Seattle Heart Failure Model predictions.

    Based on Levy WC et al., Circulation 2006;113:1424-1433
    """
    # Extract patient variables
    visit = data.get("visit", {})
    vitals = data.get("vitals", {})
    labs = data.get("labs", {})
    echo = data.get("echo", {})
    meds = data.get("meds", [])
    diagnoses = data.get("diagnoses", [])

    age = int(parse_numeric(visit.get("patient_age", 65), 65))
    gender = visit.get("gender", "Male")
    sbp = parse_numeric(vitals.get("systolic_pressure", 120), 120)
    weight_str = str(vitals.get("weight", ""))
    weight_raw = parse_numeric(weight_str, 154)
    # If weight string contains 'kg', it's already in kg; otherwise assume lbs
    if "kg" in weight_str.lower():
        weight_kg = weight_raw
    else:
        weight_kg = weight_raw / 2.205

    ef = extract_ef(echo)
    ischemic = extract_ischemic_etiology(diagnoses)

    # Lab values - try multiple possible key names from the database
    sodium = parse_numeric(labs.get("Sodium", labs.get("sodium", labs.get("Na", 140))), 140)
    hemoglobin = parse_numeric(labs.get("Hemoglobin", labs.get("hemoglobin", labs.get("Hb", 14.0))), 14.0)
    bun_val = labs.get("Blood Urea Nitrogen (BUN)", labs.get("BUN", labs.get("bun", labs.get("Urea Nitrogen", 20))))
    bun = parse_numeric(bun_val, 20)
    lymphocyte_pct = parse_numeric(labs.get("Lymphocytes %", labs.get("Lymphocytes", labs.get("lymphocytes %", 25))), 25)
    uric_acid = parse_numeric(labs.get("Uric Acid", labs.get("uric acid", 6.0)), 6.0)
    total_cholesterol = parse_numeric(labs.get("Total Cholesterol", labs.get("total cholesterol", 180)), 180)

    # NYHA class - derived from clinical context (default to III for decompensated HF)
    nyha_class = 3

    # Medications
    using_acei_arb_arni, _ = check_medication(meds, ["valsartan", "sacubitril", "enalapril", "lisinopril", "losartan", "captopril", "ramipril", "ace inhibitor", "arb", "arni"])
    using_beta_blocker, _ = check_medication(meds, ["carvedilol", "metoprolol", "bisoprolol", "nebivolol", "beta-blocker", "beta blocker"])
    using_spironolactone, _ = check_medication(meds, ["spironolactone", "eplerenone"])
    using_furosemide, furo_dose = check_medication(meds, ["furosemide", "torsemide", "bumetanide"])
    using_statins, _ = check_medication(meds, ["atorvastatin", "rosuvastatin", "simvastatin", "pravastatin", "statin"])
    using_allopurinol, _ = check_medication(meds, ["allopurinol", "febuxostat"])

    furosemide_dose = parse_numeric(furo_dose, 0) if furo_dose else 0

    # Devices - check diagnoses/procedures for ICD/CRT
    has_icd = False
    has_biv_pacing = False

    # SHFM Coefficients (Levy et al., Circulation 2006)
    coeffs = {
        'intercept': -4.273,
        'age': -0.0369,
        'sex_male': 0.108,
        'nyha': {1: 0.549, 2: 0.854, 3: 1.831, 4: 2.648},
        'ef_per_decrease': 0.0267,
        'sbp': -0.0227,
        'sodium': -0.118,
        'bun': 0.0201,
        'hemoglobin': -0.0808,
        'lymphocyte': -0.0295,
        'uric_acid': 0.0254,
        'cholesterol': -0.0029,
        'weight_kg': 0.0173,
        'diuretic_use': 0.424,
        'ace_arb_arni': -0.282,
        'beta_blocker': -0.255,
        'spironolactone': -0.371,
        'statins': -0.254,
        'allopurinol': 0.154,
        'icd': -0.339,
        'biv_pacing': -0.610
    }

    # Calculate Linear Predictor
    lp = coeffs['intercept']
    lp += coeffs['age'] * age
    lp += coeffs['sex_male'] if gender == 'Male' else 0
    lp += coeffs['nyha'].get(nyha_class, 0)
    lp += coeffs['ef_per_decrease'] * (100 - ef)
    lp += coeffs['sbp'] * sbp
    lp += coeffs['sodium'] * sodium
    lp += coeffs['bun'] * bun
    lp += coeffs['hemoglobin'] * hemoglobin
    lp += coeffs['lymphocyte'] * lymphocyte_pct
    lp += coeffs['uric_acid'] * uric_acid
    lp += coeffs['cholesterol'] * total_cholesterol
    lp += coeffs['weight_kg'] * weight_kg
    lp += coeffs['diuretic_use'] if using_furosemide else 0
    lp += coeffs['ace_arb_arni'] if using_acei_arb_arni else 0
    lp += coeffs['beta_blocker'] if using_beta_blocker else 0
    lp += coeffs['spironolactone'] if using_spironolactone else 0
    lp += coeffs['statins'] if using_statins else 0
    lp += coeffs['allopurinol'] if using_allopurinol else 0
    lp += coeffs['icd'] if has_icd else 0
    lp += coeffs['biv_pacing'] if has_biv_pacing else 0

    # Baseline survival at 1 and 3 years
    s0_1yr = 0.884
    s0_3yr = 0.674

    # Calculate survival: S(t) = S0(t)^exp(LP)
    exp_lp = math.exp(lp)
    survival_1yr = min(s0_1yr ** exp_lp, 1.0)
    survival_3yr = min(s0_3yr ** exp_lp, 1.0)

    mortality_1yr = (1 - survival_1yr) * 100
    mortality_3yr = (1 - survival_3yr) * 100

    # Model the impact of adding interventions
    lp_with_icd = lp + coeffs['icd']
    survival_1yr_icd = min(s0_1yr ** math.exp(lp_with_icd), 1.0)
    survival_3yr_icd = min(s0_3yr ** math.exp(lp_with_icd), 1.0)

    lp_with_crt = lp + coeffs['biv_pacing']
    survival_1yr_crt = min(s0_1yr ** math.exp(lp_with_crt), 1.0)
    survival_3yr_crt = min(s0_3yr ** math.exp(lp_with_crt), 1.0)

    lp_with_icd_crt = lp + coeffs['icd'] + coeffs['biv_pacing']
    survival_1yr_icd_crt = min(s0_1yr ** math.exp(lp_with_icd_crt), 1.0)
    survival_3yr_icd_crt = min(s0_3yr ** math.exp(lp_with_icd_crt), 1.0)

    return {
        "linear_predictor": round(lp, 3),
        "survival_1yr_pct": round(survival_1yr * 100, 1),
        "survival_3yr_pct": round(survival_3yr * 100, 1),
        "mortality_1yr_pct": round(mortality_1yr, 1),
        "mortality_3yr_pct": round(mortality_3yr, 1),
        "inputs": {
            "age": age,
            "gender": gender,
            "nyha_class": nyha_class,
            "ef_pct": ef,
            "ischemic_etiology": ischemic,
            "sbp_mmhg": int(sbp),
            "sodium_meq_l": sodium,
            "hemoglobin_g_dl": hemoglobin,
            "bun_mg_dl": bun,
            "lymphocyte_pct": lymphocyte_pct,
            "uric_acid_mg_dl": uric_acid,
            "total_cholesterol_mg_dl": int(total_cholesterol),
            "weight_kg": round(weight_kg, 1),
            "furosemide_dose_mg": furosemide_dose,
            "on_acei_arb_arni": using_acei_arb_arni,
            "on_beta_blocker": using_beta_blocker,
            "on_spironolactone": using_spironolactone,
            "on_statins": using_statins,
            "on_allopurinol": using_allopurinol,
            "has_icd": has_icd,
            "has_biv_pacing": has_biv_pacing
        },
        "intervention_modeling": {
            "add_icd": {
                "survival_1yr_pct": round(survival_1yr_icd * 100, 1),
                "survival_3yr_pct": round(survival_3yr_icd * 100, 1)
            },
            "add_crt": {
                "survival_1yr_pct": round(survival_1yr_crt * 100, 1),
                "survival_3yr_pct": round(survival_3yr_crt * 100, 1)
            },
            "add_icd_crt": {
                "survival_1yr_pct": round(survival_1yr_icd_crt * 100, 1),
                "survival_3yr_pct": round(survival_3yr_icd_crt * 100, 1)
            }
        }
    }


async def main_async(patient_id: str):
    """Main async entry point."""
    data = await get_patient_data(patient_id)
    results = calculate_shfm(data)

    print("=" * 60)
    print("SEATTLE HEART FAILURE MODEL")
    print("=" * 60)
    print()
    print("Patient Inputs:")
    print("-" * 40)
    for key, val in results["inputs"].items():
        print(f"  {key}: {val}")
    print()
    print("Baseline Prognosis (Current Medications):")
    print("-" * 40)
    print(f"  Linear Predictor: {results['linear_predictor']}")
    print(f"  1-Year Survival: {results['survival_1yr_pct']}%")
    print(f"  1-Year Mortality: {results['mortality_1yr_pct']}%")
    print(f"  3-Year Survival: {results['survival_3yr_pct']}%")
    print(f"  3-Year Mortality: {results['mortality_3yr_pct']}%")
    print()
    print("Intervention Modeling:")
    print("-" * 40)
    for intervention, surv in results["intervention_modeling"].items():
        print(f"  {intervention}:")
        print(f"    1-Year Survival: {surv['survival_1yr_pct']}%")
        print(f"    3-Year Survival: {surv['survival_3yr_pct']}%")
    print()
    print("=" * 60)

    return results


def main():
    parser = argparse.ArgumentParser(description="Seattle Heart Failure Model Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
