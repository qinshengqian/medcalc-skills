#!/usr/bin/env python3
"""
Mumtaz Score for Readmission in Cirrhosis
==========================================
Predicts 30-day readmission risk in patients with decompensated cirrhosis
at the time of hospital discharge.

Reference:
  Mumtaz K, et al. Validation of Risk Score in Predicting Early Readmissions
  in Decompensated Cirrhotic Patients. Hepatology. 2019.

Usage:
  python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import argparse
import asyncio
from datetime import datetime

# ---------------------------------------------------------------------------
# MCP helpers
# ---------------------------------------------------------------------------
from mymcp.manager import MCPManager


async def run_sql(query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query},
        )
        # result may be a string-wrapped JSON or already parsed
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result

        # The MCP tool returns: [{"sql_id": 0, "result": [{...}, ...]}]
        # We need to extract the actual data rows from this structure
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                rows = first_item["result"]
            else:
                rows = parsed
        elif isinstance(parsed, dict) and "result" in parsed:
            rows = parsed["result"]
        else:
            rows = parsed if isinstance(parsed, list) else []
        return rows
    finally:
        await manager.cleanup()


# ---------------------------------------------------------------------------
# Data extraction queries
# ---------------------------------------------------------------------------

def build_patient_query(patient_id: str) -> str:
    return f"""
    SELECT patient_id, gender, birth_date
    FROM patient_information
    WHERE patient_id = '{patient_id}'
    """


def build_visit_query(patient_id: str) -> str:
    return f"""
    SELECT patient_id, visit_id, patient_age, admission_time, discharge_time
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}'
    ORDER BY discharge_time DESC NULLS LAST
    LIMIT 1
    """


def build_admission_query(patient_id: str) -> str:
    return f"""
    SELECT patient_id, visit_id, personal_history, past_medical_history,
           discharge_diagnosis, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY record_time DESC
    LIMIT 1
    """


def build_diagnosis_query(patient_id: str) -> str:
    return f"""
    SELECT patient_id, visit_id, diagnosis_code, diagnosis_name,
           diagnosis_class_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    """


def build_order_query(patient_id: str) -> str:
    return f"""
    SELECT patient_id, visit_id, order_name, order_class, order_type,
           procedure_name, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    """


# ---------------------------------------------------------------------------
# Variable extraction helpers
# ---------------------------------------------------------------------------

def extract_age(visit_row: dict, patient_row: dict) -> int:
    """Return patient age at admission."""
    if visit_row and visit_row.get("patient_age"):
        return int(visit_row["patient_age"])
    # Fallback: compute from birth_date
    if patient_row and patient_row.get("birth_date"):
        bd = datetime.strptime(patient_row["birth_date"], "%Y-%m-%d")
        return (datetime.now() - bd).days // 365
    raise ValueError("Cannot determine patient age")


def extract_primary_payer(admission_row: dict) -> str:
    """Infer primary payer from personal_history text."""
    personal = (admission_row.get("personal_history") or "").lower()
    if "medicaid" in personal:
        return "Medicaid"
    if "medicare" in personal:
        return "Medicare"
    if "private" in personal or "commercial" in personal:
        return "Private insurance"
    if "self-pay" in personal or "self pay" in personal or "uninsured" in personal:
        return "Self-pay"
    if "no charge" in personal:
        return "No charge or other"
    return "Other"


def extract_disposition(admission_row: dict) -> str:
    """Infer discharge disposition from available text fields."""
    # The EHR may not have a structured disposition field.
    # Default to Routine unless evidence of transfer, home health, or AMA.
    combined = " ".join([
        admission_row.get("personal_history") or "",
        admission_row.get("past_medical_history") or "",
        admission_row.get("discharge_diagnosis") or "",
    ]).lower()
    if "against medical advice" in combined or "ama" in combined:
        return "Against medical advice"
    if "home health" in combined or "home care" in combined:
        return "Home health care"
    if "transfer" in combined and "skilled" in combined:
        return "Transfer"
    return "Routine"


# Elixhauser comorbidity keywords (common subset used in the Mumtaz derivation)
ELIXHAUSER_KEYWORDS = [
    "hypertension",
    "diabetes",
    "copd",
    "chronic obstructive pulmonary",
    "heart failure",
    "congestive heart",
    "obesity",
    "renal failure",
    "chronic kidney disease",
    "ckd",
    "peripheral vascular",
    "valvular",
    "pulmonary circulation",
    "paralysis",
    "neurological",
    "chronic pulmonary",
    "hypothyroid",
    "lymphoma",
    "metastatic",
    "solid tumor",
    "rheumatoid",
    "coagulopathy",
    "weight loss",
    "fluid disorder",
    "anemia",
    "alcohol abuse",
    "drug abuse",
    "psychoses",
    "depression",
]


def count_elixhauser(diagnoses: list) -> int:
    """Count distinct Elixhauser comorbidities from diagnosis names."""
    found = set()
    for d in diagnoses:
        name = (d.get("diagnosis_name") or "").lower()
        for kw in ELIXHAUSER_KEYWORDS:
            if kw in name and kw not in found:
                found.add(kw)
    return len(found)


def has_diagnosis(diagnoses: list, keyword: str) -> bool:
    """Check if any diagnosis contains the keyword."""
    for d in diagnoses:
        name = (d.get("diagnosis_name") or "").lower()
        if keyword in name:
            return True
    return False


def is_non_alcoholic_etiology(diagnoses: list) -> bool:
    """Check for non-alcoholic cirrhosis etiology (NASH, NAFLD, etc.)."""
    for d in diagnoses:
        name = (d.get("diagnosis_name") or "").lower()
        code = (d.get("diagnosis_code") or "").upper()
        if "nash" in name or "nonalcoholic" in name or "nafld" in name:
            return True
        if code == "K75.81":
            return True
    return False


def had_paracentesis(orders: list) -> bool:
    """Check if paracentesis was performed during admission."""
    for o in orders:
        name = (o.get("order_name") or "").lower()
        proc = (o.get("procedure_name") or "").lower()
        if "paracentesis" in name or "paracentesis" in proc:
            return True
    return False


def had_hemodialysis(orders: list) -> bool:
    """Check if hemodialysis was performed during admission."""
    for o in orders:
        name = (o.get("order_name") or "").lower()
        proc = (o.get("procedure_name") or "").lower()
        if "hemodialysis" in name or "dialysis" in name or "hemodialysis" in proc or "dialysis" in proc:
            return True
    return False


# ---------------------------------------------------------------------------
# Score calculation
# ---------------------------------------------------------------------------

def calculate_mumtaz_score(
    age: int,
    primary_payer: str,
    elixhauser_count: int,
    non_alcoholic: bool,
    ascites: bool,
    hepatic_encephalopathy: bool,
    variceal_bleeding: bool,
    hepatocellular_carcinoma: bool,
    paracentesis: bool,
    hemodialysis: bool,
    disposition: str,
) -> dict:
    """Calculate the Mumtaz Readmission Risk Score."""
    score = 0
    breakdown = {}

    # Age
    if 18 <= age <= 39:
        pts = 7
    elif 40 <= age <= 64:
        pts = 4
    else:
        pts = 0
    score += pts
    breakdown["age"] = {"value": age, "points": pts}

    # Primary payer
    payer_map = {
        "Medicare": 4,
        "Medicaid": 5,
        "Private insurance": 0,
        "Self-pay": -3,
        "No charge or other": -1,
    }
    pts = payer_map.get(primary_payer, -1)  # default to "other"
    score += pts
    breakdown["primary_payer"] = {"value": primary_payer, "points": pts}

    # Elixhauser Comorbidity Index
    pts = 2 if elixhauser_count >= 3 else 0
    score += pts
    breakdown["elixhauser_comorbidity_index"] = {"value": elixhauser_count, "points": pts}

    # Non-alcoholic etiology
    pts = 2 if non_alcoholic else 0
    score += pts
    breakdown["non_alcoholic_etiology"] = {"value": non_alcoholic, "points": pts}

    # Ascites
    pts = 5 if ascites else 0
    score += pts
    breakdown["ascites"] = {"value": ascites, "points": pts}

    # Hepatic encephalopathy
    pts = 4 if hepatic_encephalopathy else 0
    score += pts
    breakdown["hepatic_encephalopathy"] = {"value": hepatic_encephalopathy, "points": pts}

    # Variceal bleeding
    pts = -7 if variceal_bleeding else 0
    score += pts
    breakdown["variceal_bleeding"] = {"value": variceal_bleeding, "points": pts}

    # Hepatocellular carcinoma
    pts = 3 if hepatocellular_carcinoma else 0
    score += pts
    breakdown["hepatocellular_carcinoma"] = {"value": hepatocellular_carcinoma, "points": pts}

    # Paracentesis during admission
    pts = 4 if paracentesis else 0
    score += pts
    breakdown["paracentesis"] = {"value": paracentesis, "points": pts}

    # Hemodialysis during admission
    pts = 7 if hemodialysis else 0
    score += pts
    breakdown["hemodialysis"] = {"value": hemodialysis, "points": pts}

    # Disposition
    disp_map = {
        "Routine": 0,
        "Transfer": -1,
        "Home health care": 1,
        "Against medical advice": 10,
    }
    pts = disp_map.get(disposition, 0)
    score += pts
    breakdown["disposition"] = {"value": disposition, "points": pts}

    # Risk category
    if score < 15:
        risk = "Low"
    elif score < 25:
        risk = "Intermediate"
    else:
        risk = "High"

    return {
        "mumtaz_score": score,
        "risk_category": risk,
        "breakdown": breakdown,
    }


# ---------------------------------------------------------------------------
# Main orchestration
# ---------------------------------------------------------------------------

async def compute_for_patient(patient_id: str) -> dict:
    """Fetch EHR data and compute the Mumtaz Score."""
    # 1. Fetch data
    patient_rows = await run_sql(build_patient_query(patient_id))
    visit_rows = await run_sql(build_visit_query(patient_id))
    admission_rows = await run_sql(build_admission_query(patient_id))
    diagnosis_rows = await run_sql(build_diagnosis_query(patient_id))
    order_rows = await run_sql(build_order_query(patient_id))

    patient_row = patient_rows[0] if patient_rows else {}
    visit_row = visit_rows[0] if visit_rows else {}
    admission_row = admission_rows[0] if admission_rows else {}
    diagnoses = diagnosis_rows or []
    orders = order_rows or []

    # 2. Extract variables
    age = extract_age(visit_row, patient_row)
    primary_payer = extract_primary_payer(admission_row)
    disposition = extract_disposition(admission_row)
    elixhauser_count = count_elixhauser(diagnoses)
    non_alcoholic = is_non_alcoholic_etiology(diagnoses)
    ascites = has_diagnosis(diagnoses, "ascites")
    hepatic_encephalopathy = has_diagnosis(diagnoses, "encephalopathy")
    variceal_bleeding = has_diagnosis(diagnoses, "variceal bleeding") or has_diagnosis(diagnoses, "variceal hemorrhage")
    hepatocellular_carcinoma = has_diagnosis(diagnoses, "hepatocellular carcinoma") or has_diagnosis(diagnoses, "hcc")
    paracentesis = had_paracentesis(orders)
    hemodialysis = had_hemodialysis(orders)

    # 3. Calculate score
    result = calculate_mumtaz_score(
        age=age,
        primary_payer=primary_payer,
        elixhauser_count=elixhauser_count,
        non_alcoholic=non_alcoholic,
        ascites=ascites,
        hepatic_encephalopathy=hepatic_encephalopathy,
        variceal_bleeding=variceal_bleeding,
        hepatocellular_carcinoma=hepatocellular_carcinoma,
        paracentesis=paracentesis,
        hemodialysis=hemodialysis,
        disposition=disposition,
    )

    result["patient_id"] = patient_id
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Mumtaz Score for Readmission in Cirrhosis"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR"
    )
    args = parser.parse_args()

    result = asyncio.run(compute_for_patient(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
