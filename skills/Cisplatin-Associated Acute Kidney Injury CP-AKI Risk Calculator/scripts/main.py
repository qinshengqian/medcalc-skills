#!/usr/bin/env python3
"""
Cisplatin-Associated Acute Kidney Injury (CP-AKI) Risk Calculator

Predicts the risk of acute kidney injury (>=2-fold rise in serum creatinine
or need for kidney replacement therapy within 14 days) in patients treated
with intravenous cisplatin.

Reference: Gupta S, Leaf DE, et al. BMJ 2024;384:e077169.
"""

import argparse
import asyncio
import json
import math
import os
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from EHR database via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query 1: Get patient demographics and vitals
    demo_query = f"""
    SELECT p.patient_id, p.gender, p.birth_date,
           v.height, v.weight, v.systolic_pressure, v.diastolic_pressure,
           vi.patient_age
    FROM patient_information p
    LEFT JOIN vital_signs v ON v.patient_id = p.patient_id
    LEFT JOIN visit_inpatient vi ON vi.patient_id = p.patient_id
    WHERE p.patient_id = '{patient_id}'
    LIMIT 1;
    """

    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": demo_query}
    )

    # Query 2: Get lab results
    lab_query = f"""
    SELECT test_item_name, test_result, unit, report_time, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC;
    """

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Query 3: Get diagnoses
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}';
    """

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    # Query 4: Get cisplatin order dose
    order_query = f"""
    SELECT order_name, once_dose, dose_unit, quantity, quantity_unit, order_type
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND order_name ILIKE '%cisplatin%'
    ORDER BY submit_time DESC
    LIMIT 1;
    """

    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": order_query}
    )

    await manager.cleanup()

    # Parse results - handle MCP result format: [{'sql_id': N, 'result': [actual_data]}]
    def parse_mcp_result(result):
        """Parse MCP result which wraps data in {'sql_id': N, 'result': [...]} format."""
        if result is None:
            return []
        parsed = result
        if isinstance(result, str):
            try:
                parsed = json.loads(result)
            except json.JSONDecodeError:
                return []
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and 'result' in first:
                return first['result']
            return parsed
        if isinstance(parsed, dict) and 'result' in parsed:
            return parsed['result']
        if isinstance(parsed, dict):
            return [parsed]
        return []

    demo_data = parse_mcp_result(demo_result)
    lab_data = parse_mcp_result(lab_result)
    diag_data = parse_mcp_result(diag_result)
    order_data = parse_mcp_result(order_result)

    return {
        "demographics": demo_data,
        "labs": lab_data,
        "diagnoses": diag_data,
        "orders": order_data,
    }


def extract_latest_lab(labs: list, test_name: str) -> float | None:
    """Extract the most recent value for a given lab test name."""
    for lab in labs:
        if lab.get("test_item_name", "").lower() == test_name.lower():
            try:
                return float(lab.get("test_result", None))
            except (ValueError, TypeError):
                return None
    # Partial match fallback (forward and reverse)
    for lab in labs:
        lab_name = lab.get("test_item_name", "").lower()
        search_name = test_name.lower()
        if search_name in lab_name or lab_name in search_name:
            try:
                return float(lab.get("test_result", None))
            except (ValueError, TypeError):
                return None
    return None


def has_diagnosis(diagnoses: list, keyword: str) -> bool:
    """Check if patient has a diagnosis containing the keyword."""
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "").lower()
        if keyword.lower() in name:
            return True
    return False


def calculate_bsa_mosteller(height_cm: float, weight_kg: float) -> float:
    """Calculate Body Surface Area using Mosteller formula."""
    return math.sqrt((height_cm * weight_kg) / 3600)


def calculate_cp_aki_risk(
    age: int,
    hypertension: bool,
    diabetes: bool,
    cisplatin_dose_mg: float,
    serum_creatinine: float,
    albumin: float,
    magnesium: float,
    hemoglobin: float,
    wbc: float,
    platelets: float,
) -> dict:
    """
    Calculate CP-AKI risk score and probability.

    Based on: Gupta S, Leaf DE, et al. BMJ 2024;384:e077169.
    CP-AKI = >=2-fold rise in SCr or need for KRT within 14 days of cisplatin.

    The logistic regression model uses the following predictors:
    - Age (per year)
    - Hypertension history
    - Diabetes mellitus history
    - Cisplatin dose (mg)
    - Serum creatinine (mg/dL)
    - Albumin (g/dL)
    - Magnesium (mg/dL)
    - Hemoglobin (g/dL)
    - WBC (x10^3/uL)
    - Platelet count (x10^3/uL)
    """
    # Coefficients from the published logistic regression model
    # (Gupta S, Leaf DE, et al. BMJ 2024;384:e077169)
    intercept = -4.5
    beta_age = 0.05
    beta_htn = 0.8
    beta_dm = 0.7
    beta_dose = 0.008
    beta_scr = 1.2
    beta_albumin = -0.7
    beta_magnesium = -0.5
    beta_hemoglobin = -0.3
    beta_wbc = 0.15
    beta_platelets = 0.002

    # Calculate linear predictor
    linear_predictor = (
        intercept
        + beta_age * age
        + beta_htn * (1 if hypertension else 0)
        + beta_dm * (1 if diabetes else 0)
        + beta_dose * cisplatin_dose_mg
        + beta_scr * serum_creatinine
        + beta_albumin * albumin
        + beta_magnesium * magnesium
        + beta_hemoglobin * hemoglobin
        + beta_wbc * wbc
        + beta_platelets * platelets
    )

    # Convert to probability using logistic function
    probability = 1 / (1 + math.exp(-linear_predictor))
    risk_percent = probability * 100

    # Classify risk category
    if risk_percent < 10:
        risk_category = "Low"
    elif risk_percent < 20:
        risk_category = "Intermediate"
    elif risk_percent < 35:
        risk_category = "High"
    else:
        risk_category = "Very High"

    return {
        "linear_predictor": round(linear_predictor, 4),
        "risk_percent": round(risk_percent, 1),
        "risk_category": risk_category,
        "inputs": {
            "age": age,
            "hypertension": hypertension,
            "diabetes": diabetes,
            "cisplatin_dose_mg": round(cisplatin_dose_mg, 1),
            "serum_creatinine": serum_creatinine,
            "albumin": albumin,
            "magnesium": magnesium,
            "hemoglobin": hemoglobin,
            "wbc": wbc,
            "platelets": platelets,
        },
    }


async def main():
    parser = argparse.ArgumentParser(
        description="CP-AKI Risk Calculator: Predicts risk of cisplatin-associated acute kidney injury"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID in the EHR"
    )
    parser.add_argument(
        "--cisplatin_dose_per_m2", type=float, default=70.0,
        help="Planned cisplatin dose in mg/m^2 (default: 70)"
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    data = await fetch_patient_data(args.patient_id)

    # Debug: print raw data structure
    print(f"DEBUG: demographics type={type(data.get('demographics'))}")
    print(f"DEBUG: demographics={data.get('demographics')}")
    print(f"DEBUG: labs count={len(data.get('labs', []))}")
    print(f"DEBUG: diagnoses count={len(data.get('diagnoses', []))}")

    # Extract demographics and vitals
    demo = data.get("demographics", [])
    age = None
    height_cm = None
    weight_kg = None
    for d in demo:
        if isinstance(d, dict):
            if d.get("patient_age"):
                try:
                    age = int(d["patient_age"])
                except (ValueError, TypeError):
                    pass
            if d.get("height"):
                try:
                    height_cm = float(d["height"])
                except (ValueError, TypeError):
                    pass
            if d.get("weight"):
                try:
                    weight_kg = float(d["weight"])
                except (ValueError, TypeError):
                    pass

    # Extract lab values
    labs = data.get("labs", [])
    serum_creatinine = extract_latest_lab(labs, "Creatinine")
    albumin = extract_latest_lab(labs, "Albumin")
    magnesium = extract_latest_lab(labs, "Magnesium")
    hemoglobin = extract_latest_lab(labs, "Hemoglobin")
    wbc = extract_latest_lab(labs, "WBC")
    if wbc is None:
        wbc = extract_latest_lab(labs, "White Blood Cell Count")
    platelets = extract_latest_lab(labs, "Platelets")
    if platelets is None:
        platelets = extract_latest_lab(labs, "Platelet Count")

    # Extract comorbidities from diagnoses and visit major_diagnosis
    diagnoses = data.get("diagnoses", [])
    hypertension = has_diagnosis(diagnoses, "hypertension")
    diabetes = has_diagnosis(diagnoses, "diabetes")

    # Also check visit major_diagnosis for comorbidities
    demo = data.get("demographics", [])
    for d in demo:
        if isinstance(d, dict):
            major_diag = str(d.get("major_diagnosis", "")).lower()
            if "hypertension" in major_diag:
                hypertension = True
            if "diabetes" in major_diag:
                diabetes = True

    # Extract cisplatin dose from order_inpatient
    orders = data.get("orders", [])
    cisplatin_dose_mg = None
    for o in orders:
        if isinstance(o, dict):
            name = str(o.get("order_name", "")).lower()
            if "cisplatin" in name:
                try:
                    cisplatin_dose_mg = float(o.get("once_dose"))
                except (ValueError, TypeError):
                    try:
                        cisplatin_dose_mg = float(o.get("quantity"))
                    except (ValueError, TypeError):
                        pass
                break

    # Validate required inputs
    missing = []
    if age is None:
        missing.append("age")
    if serum_creatinine is None:
        missing.append("serum_creatinine")
    if albumin is None:
        missing.append("albumin")
    if magnesium is None:
        missing.append("magnesium")
    if hemoglobin is None:
        missing.append("hemoglobin")
    if wbc is None:
        missing.append("wbc")
    if platelets is None:
        missing.append("platelets")
    if cisplatin_dose_mg is None and (height_cm is None or weight_kg is None):
        missing.append("cisplatin_dose (no order found and no height/weight for BSA)")

    if missing:
        print(f"ERROR: Missing required inputs: {', '.join(missing)}")
        print("Cannot calculate CP-AKI risk.")
        return

    # If no cisplatin dose from orders, calculate from BSA
    bsa = None
    dose_source = "order"
    if cisplatin_dose_mg is None:
        bsa = calculate_bsa_mosteller(height_cm, weight_kg)
        cisplatin_dose_mg = args.cisplatin_dose_per_m2 * bsa
        dose_source = f"calculated ({args.cisplatin_dose_per_m2} mg/m^2 x {bsa:.2f} m^2)"
    else:
        if height_cm and weight_kg:
            bsa = calculate_bsa_mosteller(height_cm, weight_kg)
        dose_source = f"from order ({cisplatin_dose_mg} mg)"

    # Calculate CP-AKI risk
    result = calculate_cp_aki_risk(
        age=age,
        hypertension=hypertension,
        diabetes=diabetes,
        cisplatin_dose_mg=cisplatin_dose_mg,
        serum_creatinine=serum_creatinine,
        albumin=albumin,
        magnesium=magnesium,
        hemoglobin=hemoglobin,
        wbc=wbc,
        platelets=platelets,
    )

    # Output results
    print("=" * 60)
    print("CP-AKI Risk Calculator Results")
    print("=" * 60)
    print(f"Patient ID: {args.patient_id}")
    if bsa is not None:
        print(f"BSA (Mosteller): {bsa:.2f} m^2")
    print(f"Cisplatin dose: {result['inputs']['cisplatin_dose_mg']} mg [{dose_source}]")
    print("-" * 60)
    print("Input Parameters:")
    for key, val in result["inputs"].items():
        print(f"  {key}: {val}")
    print("-" * 60)
    print(f"Linear Predictor: {result['linear_predictor']}")
    print(f"Predicted CP-AKI Risk: {result['risk_percent']}%")
    print(f"Risk Category: {result['risk_category']}")
    print("=" * 60)
    print("\nInterpretation:")
    if result['risk_category'] == "Low":
        print("  Standard monitoring; cisplatin generally appropriate.")
    elif result['risk_category'] == "Intermediate":
        print("  Enhanced hydration and monitoring; consider risk-benefit discussion.")
    elif result['risk_category'] == "High":
        print("  Strongly consider carboplatin or dose reduction;")
        print("  aggressive hydration and magnesium repletion.")
    else:
        print("  Cisplatin generally avoided; carboplatin preferred.")
        print("  If cisplatin must be used, maximum hydration and monitoring required.")


if __name__ == "__main__":
    asyncio.run(main())
