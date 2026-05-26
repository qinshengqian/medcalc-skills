import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def run_sql(manager, query):
    """Execute a SQL query and return parsed rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result
    # Result format: list of dicts with sql_id and result keys
    rows = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and "result" in item:
                rows.extend(item["result"])
            elif isinstance(item, dict):
                rows.append(item)
            else:
                rows.append(item)
    return rows


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database for OSIRIS calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query 1: Get age from visit_inpatient
    age_query = f"""
    SELECT patient_age
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    ORDER BY admission_time DESC NULLS LAST
    LIMIT 1
    """
    age_rows = await run_sql(manager, age_query)

    # Query 2: Get medical history from examination_report
    exam_query = f"""
    SELECT medical_history, clinic_diag_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    ORDER BY report_time DESC NULLS LAST
    """
    exam_rows = await run_sql(manager, exam_query)

    # Query 3: Get diagnosis names from diagnostic_record
    dx_query = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    """
    dx_rows = await run_sql(manager, dx_query)

    # Query 4: Get weight from vital_signs
    weight_query = f"""
    SELECT weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    AND weight IS NOT NULL
    ORDER BY measure_time DESC NULLS LAST
    LIMIT 1
    """
    weight_rows = await run_sql(manager, weight_query)

    # Query 5: Get past medical history and personal history from admission_record
    admit_query = f"""
    SELECT past_medical_history, personal_history, family_history
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    AND is_valid IS NOT FALSE
    ORDER BY admission_time DESC NULLS LAST
    """
    admit_rows = await run_sql(manager, admit_query)

    await manager.cleanup()

    return {
        "age_rows": age_rows,
        "exam_rows": exam_rows,
        "dx_rows": dx_rows,
        "weight_rows": weight_rows,
        "admit_rows": admit_rows
    }


def parse_age(age_rows: list) -> int:
    """Extract age from query result rows."""
    for row in age_rows:
        if isinstance(row, dict):
            age = row.get("patient_age")
            if age is not None:
                return int(age)
    return None


def parse_clinical_text(exam_rows: list, dx_rows: list, admit_rows: list = None) -> str:
    """Combine all clinical text from exam reports, diagnosis records, and admission records."""
    texts = []
    for row in exam_rows:
        if isinstance(row, dict):
            if row.get("medical_history"):
                texts.append(row["medical_history"])
            if row.get("clinic_diag_name"):
                texts.append(row["clinic_diag_name"])
    for row in dx_rows:
        if isinstance(row, dict):
            if row.get("diagnosis_name"):
                texts.append(row["diagnosis_name"])
    if admit_rows:
        for row in admit_rows:
            if isinstance(row, dict):
                if row.get("past_medical_history"):
                    texts.append(row["past_medical_history"])
                if row.get("personal_history"):
                    texts.append(row["personal_history"])
                if row.get("family_history"):
                    texts.append(row["family_history"])
    return " ".join(texts)


def extract_weight_kg(clinical_text: str) -> float:
    """Extract weight in kg from clinical text."""
    # Look for patterns like "56.0 kg", "weight 56 kg", "low body weight (56.0 kg)"
    match = re.search(r'(?:weight[^0-9]{0,20})?(\d+\.?\d*)\s*kg', clinical_text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    # Try broader pattern
    match = re.search(r'(\d+\.?\d*)\s*kg', clinical_text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    return None


def extract_hrt_status(clinical_text: str) -> bool:
    """Determine if patient is currently on HRT from clinical text."""
    text_lower = clinical_text.lower()
    # Negative indicators (check first - these take priority)
    if re.search(r'not on (estrogen|hrt|hormone)', text_lower):
        return False
    if re.search(r'no (estrogen|hrt|hormone replacement)', text_lower):
        return False
    # Positive indicators
    if re.search(r'on (estrogen|hrt|hormone replacement)', text_lower):
        return True
    if re.search(r'takes (estrogen|hrt)', text_lower):
        return True
    # Default to False if unclear
    return False


def extract_prior_fracture(clinical_text: str) -> bool:
    """Determine if patient has a history of prior low-impact fracture."""
    text_lower = clinical_text.lower()
    # Check for negation patterns first (these take priority)
    if re.search(r'no\s+(history\s+of\s+)?(fragility\s+)?(prior|previous)?\s*fracture', text_lower):
        return False
    if re.search(r'(no|without)\s+(prior|previous|history\s+of|hist).{0,40}fracture', text_lower):
        return False
    if re.search(r'denies\s+(history\s+of\s+)?.{0,20}fracture', text_lower):
        return False
    # Exclude family/parental fracture history (not the patient's own fracture)
    if re.search(r'(maternal|paternal|parental|family|mother|father|parent).{0,30}fracture', text_lower):
        # Only return False if this is NOT accompanied by the patient's own fracture
        # Remove the family history mention and re-check
        cleaned_text = re.sub(r'(maternal|paternal|parental|family|mother|father|parent).{0,30}fracture', '', text_lower)
        text_lower = cleaned_text
    # Check for prior/previous/history of fracture (positive)
    if re.search(r'(prior|previous|history\s+of|hist).{0,40}fracture', text_lower):
        return True
    # Check for low-impact fracture
    if re.search(r'low.impact.{0,20}fracture', text_lower):
        return True
    # Check for specific fracture types with context (excluding family mentions)
    if re.search(r'(radius|wrist|vertebral).{0,20}fracture', text_lower):
        return True
    # Check for "fracture" in diagnosis with history indicator
    if re.search(r'fracture.*history', text_lower):
        return True
    return False


def calculate_osiris(age: int, weight_kg: float, current_hrt: bool, prior_fracture: bool) -> dict:
    """Calculate the OSIRIS score and risk category.

    Formula (Sedrine et al. 2002, original publication):
      OSIRIS = -0.2 × age + 0.2 × weight(kg) + 2(if HRT) - 2(if prior fracture)

    Risk categories (per Sedrine et al. 2002):
      > 1    : Low risk - densitometry may be postponed
      -3 to 1: Intermediate risk - densitometry should be considered
      < -3   : High risk - densitometry strongly recommended
    """
    # Calculate OSIRIS using the original coefficient formula
    osiris_score = -0.2 * age + 0.2 * weight_kg

    # Apply adjustments
    if current_hrt:
        osiris_score += 2
    if prior_fracture:
        osiris_score -= 2

    # Determine risk category (per Sedrine et al. 2002)
    if osiris_score > 1:
        risk_category = "Low"
    elif osiris_score >= -3:
        risk_category = "Intermediate"
    else:
        risk_category = "High"

    return {
        "osiris_score": round(osiris_score, 2),
        "risk_category": risk_category,
        "inputs": {
            "age": age,
            "weight_kg": weight_kg,
            "current_hrt": current_hrt,
            "prior_low_impact_fracture": prior_fracture
        }
    }


async def main_async(patient_id: str):
    """Main async function to compute OSIRIS for a given patient."""
    data = await get_patient_data(patient_id)

    # Parse age
    age = parse_age(data["age_rows"])

    # Parse clinical text
    clinical_text = parse_clinical_text(data["exam_rows"], data["dx_rows"], data.get("admit_rows"))

    # Extract OSIRIS inputs
    weight_kg = extract_weight_kg(clinical_text)
    hrt_status = extract_hrt_status(clinical_text)
    prior_fracture = extract_prior_fracture(clinical_text)

    # Fallback: get weight from vital_signs if not found in clinical text
    if weight_kg is None:
        for row in data.get("weight_rows", []):
            if isinstance(row, dict) and row.get("weight"):
                try:
                    weight_kg = float(row["weight"])
                    break
                except (ValueError, TypeError):
                    pass

    # Validate inputs
    if age is None:
        raise ValueError(f"Could not determine age for patient {patient_id}")
    if weight_kg is None:
        raise ValueError(f"Could not determine weight for patient {patient_id}")

    # Calculate OSIRIS
    result = calculate_osiris(age, weight_kg, hrt_status, prior_fracture)

    # Output result
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Calculate OSIRIS score for a patient")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()