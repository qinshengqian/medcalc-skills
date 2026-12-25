#!/usr/bin/env python3
"""
Malnutrition Universal Screening Tool (MUST)

A 3-step screening tool to identify adults at risk of malnutrition based on:
1. BMI score
2. Unplanned weight loss score
3. Acute disease effect on nutritional intake score

Data is retrieved from the EHR database (vital_signs, admission_record, visit_inpatient, diagnostic_record).
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timedelta

from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP tool result into a list of row dicts.
    
    Handles various MCP return formats:
    - [{"sql_id": 0, "result": [...rows...]}]
    - {"result": [...rows...]}
    - [...rows...]
    - JSON string versions of the above
    """
    # First, parse string to JSON if needed
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []

    # Case 1: List with sql_id wrapper [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list):
        if not parsed:
            return []
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, dict):
                return [inner]
            elif inner is None:
                return []
        # If items are dicts without 'result' key, they're rows
        if isinstance(first, dict):
            return parsed
        # If items are strings (shouldn't happen normally)
        return []

    # Case 2: Dict with "result" key
    if isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, dict):
                return [inner]
            return []
        # The dict itself might be a single row
        return [parsed]

    return []


def parse_numeric(value):
    """Extract numeric value from a string that may include units."""
    if value is None:
        return None
    match = re.search(r'[\d.]+', str(value))
    if match:
        try:
            return float(match.group())
        except ValueError:
            return None
    return None


async def query_db(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP and return parsed rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return parse_mcp_result(result)


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from the EHR database for MUST calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get vital signs (height, weight) - most recent first
        vs_rows = await query_db(manager, f"""
            SELECT patient_id, visit_id, height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND height IS NOT NULL
              AND weight IS NOT NULL
              AND is_valid = TRUE
            ORDER BY measure_time DESC
            LIMIT 1
        """)

        # Get all historical weights for weight loss calculation
        wh_rows = await query_db(manager, f"""
            SELECT weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND weight IS NOT NULL
              AND is_valid = TRUE
            ORDER BY measure_time ASC
        """)

        # Get admission record for clinical context
        adm_rows = await query_db(manager, f"""
            SELECT admission_diagnosis, present_illness, chief_complaints, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
            ORDER BY admission_time DESC
            LIMIT 1
        """)

        # Get visit info for diagnosis context
        visit_rows = await query_db(manager, f"""
            SELECT major_diagnosis, admission_dept_name, patient_age
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
            ORDER BY admission_time DESC
            LIMIT 1
        """)

        # Get examination reports for nutritional/dietary information
        exam_rows = await query_db(manager, f"""
            SELECT exam_findings, exam_conclusion, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
            ORDER BY report_time DESC
            LIMIT 3
        """)

        # Get diagnostic records for additional clinical context
        diag_rows = await query_db(manager, f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = TRUE
            ORDER BY diagnosis_time DESC
            LIMIT 10
        """)

    finally:
        await manager.cleanup()

    # Parse vital signs (may be missing)
    height = None
    current_weight = None
    if vs_rows and isinstance(vs_rows[0], dict):
        vs_row = vs_rows[0]
        height = parse_numeric(vs_row.get("height"))
        current_weight = parse_numeric(vs_row.get("weight"))

    # Parse weight history
    weight_history = []
    for row in wh_rows:
        if isinstance(row, dict):
            w = parse_numeric(row.get("weight"))
            if w is not None:
                weight_history.append({
                    "weight": w,
                    "measure_time": row.get("measure_time")
                })

    # Parse admission record for clinical context
    clinical_context = ""
    if adm_rows and isinstance(adm_rows[0], dict):
        for field in ["present_illness", "chief_complaints", "admission_diagnosis", "document_content"]:
            val = adm_rows[0].get(field, "")
            if val and isinstance(val, str):
                clinical_context += val + " "

    # Parse visit info
    diagnosis = ""
    if visit_rows and isinstance(visit_rows[0], dict):
        diagnosis = str(visit_rows[0].get("major_diagnosis", "") or "")

    # Parse exam reports
    exam_context = ""
    for row in exam_rows:
        if isinstance(row, dict):
            for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
                val = row.get(field, "")
                if val and isinstance(val, str):
                    exam_context += val + " "

    # Parse diagnostic records
    diag_context = ""
    for row in diag_rows:
        if isinstance(row, dict):
            for field in ["diagnosis_name"]:
                val = row.get(field, "")
                if val and isinstance(val, str):
                    diag_context += val + " "

    # Combine all clinical text for analysis
    all_clinical_text = (clinical_context + " " + diagnosis + " " + exam_context + " " + diag_context).lower()

    return {
        "height_cm": height,
        "current_weight_kg": current_weight,
        "weight_history": weight_history,
        "clinical_text": all_clinical_text,
        "diagnosis": diagnosis,
    }


def calculate_bmi(height_cm: float, weight_kg: float) -> float:
    """Calculate Body Mass Index."""
    height_m = height_cm / 100
    return round(weight_kg / (height_m ** 2), 2)


def score_bmi(bmi: float) -> int:
    """
    MUST Step 1: Score BMI.
    > 20.0: 0
    18.5 - 20.0: 1
    < 18.5: 2
    """
    if bmi > 20.0:
        return 0
    elif bmi >= 18.5:
        return 1
    else:
        return 2


def calculate_weight_loss_percentage(previous_weight: float, current_weight: float) -> float:
    """Calculate percentage of unplanned weight loss."""
    if previous_weight <= 0:
        return 0.0
    return round(((previous_weight - current_weight) / previous_weight) * 100, 2)


def score_weight_loss(weight_loss_pct: float) -> int:
    """
    MUST Step 2: Score unplanned weight loss over 3-6 months.
    < 5%: 0
    5 - 10%: 1
    > 10%: 2
    """
    if weight_loss_pct < 5:
        return 0
    elif weight_loss_pct <= 10:
        return 1
    else:
        return 2


def extract_previous_weight_from_clinical_text(clinical_text: str, current_weight: float) -> float:
    """
    Attempt to extract previous/usual body weight from clinical text.
    Looks for patterns like 'weighed X kg', 'weight decreased from X to Y',
    'usual weight X', 'previous weight X', 'from X kg down to Y kg', etc.
    """
    patterns = [
        r'(?:from|decreased\s+from|dropped\s+from|usual\s+weight|previous\s+weight|weight\s+was)\s*[:\s]*\s*(\d+(?:\.\d+)?)\s*(?:kg|kilograms?)?',
        r'(\d+(?:\.\d+)?)\s*(?:kg|kilograms?)\s*(?:down\s+to|decreased\s+to|dropped\s+to)',
        r'weight\s+(?:loss|reduction|decrease)\s*(?:of|from)?\s*(\d+(?:\.\d+)?)\s*(?:kg|kilograms?)',
    ]

    for pattern in patterns:
        matches = re.findall(pattern, clinical_text, re.IGNORECASE)
        for match in matches:
            prev_wt = float(match)
            if prev_wt > current_weight and prev_wt < 300:
                return prev_wt

    return None


def extract_weight_loss_pct_from_clinical_text(clinical_text: str) -> float:
    """
    Attempt to extract weight loss percentage directly from clinical text.
    """
    patterns = [
        r'(\d+(?:\.\d+)?)\s*%\s*(?:unintentional\s+)?(?:weight\s+loss|loss\s+of\s+weight|reduction\s+in\s+weight)',
        r'(?:weight\s+loss|lost)\s*(?:of)?\s*(\d+(?:\.\d+)?)\s*%',
        r'unintentional\s+weight\s+loss.*?(\d+(?:\.\d+)?)\s*%',
    ]

    for pattern in patterns:
        matches = re.findall(pattern, clinical_text, re.IGNORECASE)
        for match in matches:
            pct = float(match)
            if 0 < pct < 100:
                return pct

    return None


def assess_acute_disease_effect(clinical_text: str) -> dict:
    """
    MUST Step 3: Assess acute disease effect on nutritional intake.

    Score 2 if the patient has had or is likely to have NO nutritional intake
    for more than 5 days.
    Score 0 otherwise.
    """
    score = 0
    rationale = "No evidence of no nutritional intake for >5 days."

    # Check for indicators of no intake >5 days
    no_intake_patterns = [
        r'no\s+(?:oral\s+)?intake\s*(?:for|>)\s*(\d+)\s*days?',
        r'nothing\s+(?:by\s+mouth|per\s+os|po)\s*(?:for|>)\s*(\d+)\s*days?',
        r'npo\s*(?:for|>)\s*(\d+)\s*days?',
        r'(?:without|no)\s+(?:eating|food|nutrition|nutritional\s+intake)\s*(?:for|>)\s*(\d+)\s*days?',
        r'(\d+)\s*days?\s*(?:without|no)\s+(?:eating|food|nutrition|nutritional\s+intake|oral\s+intake)',
    ]

    for pattern in no_intake_patterns:
        matches = re.findall(pattern, clinical_text, re.IGNORECASE)
        for match in matches:
            days = int(match)
            if days > 5:
                score = 2
                rationale = f"No nutritional intake for {days} days (>5 days)."
                return {"score": score, "rationale": rationale}

    # Check for reduced intake
    reduced_patterns = [
        r'reduced\s+(?:oral|nutritional|dietary)?\s*intake',
        r'decreased\s+(?:oral|nutritional|dietary)?\s*intake',
        r'poor\s+(?:oral\s+)?intake',
        r'moderate\s+reduction\s+in\s+intake',
        r'decreased\s+appetite',
        r'anorexia',
    ]

    has_reduced_intake = False
    for pattern in reduced_patterns:
        if re.search(pattern, clinical_text, re.IGNORECASE):
            has_reduced_intake = True
            break

    if has_reduced_intake and score == 0:
        rationale = "Reduced dietary intake noted, but no evidence of complete absence of intake for >5 days."

    return {"score": score, "rationale": rationale}


def classify_must_risk(total_score: int) -> str:
    """
    MUST Step 5: Classify overall malnutrition risk.
    0: Low risk
    1: Medium risk
    >= 2: High risk
    """
    if total_score == 0:
        return "Low"
    elif total_score == 1:
        return "Medium"
    else:
        return "High"


def get_risk_management(risk_category: str) -> str:
    """Return management recommendations based on risk category."""
    if risk_category == "Low":
        return "Routine clinical care; re-screen per institutional policy schedule."
    elif risk_category == "Medium":
        return "Observe; provide dietary advice; consider nutritional supplements; re-screen weekly in hospital, monthly in community."
    else:
        return "Treat nutritional deficit; refer to dietitian; consider enteral/parenteral nutrition support; monitor and review weekly."


async def main_async(patient_id: str, previous_weight_override: float = None,
                     weight_loss_pct_override: float = None,
                     acute_disease_score_override: int = None,
                     height_override: float = None,
                     weight_override: float = None,
                     bmi_score_override: int = None):
    """Main MUST calculation pipeline."""

    # Step 1: Retrieve patient data from EHR
    data = await get_patient_data(patient_id)
    height_cm = height_override if height_override is not None else data.get("height_cm")
    current_weight = weight_override if weight_override is not None else data.get("current_weight_kg")
    weight_history = data["weight_history"]
    clinical_text = data["clinical_text"]

    # Step 2: Calculate BMI (or use override / infer from clinical text)
    bmi = None
    bmi_score = None
    bmi_source = ""

    if bmi_score_override is not None:
        bmi_score = bmi_score_override
        bmi_source = "Manual override"
        if height_cm is not None and current_weight is not None:
            bmi = calculate_bmi(height_cm, current_weight)
    elif height_cm is not None and current_weight is not None:
        bmi = calculate_bmi(height_cm, current_weight)
        bmi_score = score_bmi(bmi)
        bmi_source = "Calculated from recorded height and weight"
    else:
        # Try to infer BMI score from clinical text
        bmi_source = "Height/weight not available in EHR;"
        # Check clinical text for cachexia, malnutrition indicators
        cachexia_patterns = [
            r'cachectic',
            r'severely\s+malnourished',
            r'significant\s+muscle\s+wasting',
            r'severe\s+malnutrition',
        ]
        moderate_patterns = [
            r'moderate\s+malnutrition',
            r'mildly\s+cachectic',
            r'underweight',
        ]

        for pattern in cachexia_patterns:
            if re.search(pattern, clinical_text, re.IGNORECASE):
                bmi_score = 2
                bmi_source += " inferred BMI score 2 from clinical documentation (cachexia/severe malnutrition)"
                break

        if bmi_score is None:
            for pattern in moderate_patterns:
                if re.search(pattern, clinical_text, re.IGNORECASE):
                    bmi_score = 1
                    bmi_source += " inferred BMI score 1 from clinical documentation (moderate malnutrition/underweight)"
                    break

        if bmi_score is None:
            # Default to 0 if no data, with warning
            bmi_score = 0
            bmi_source += " defaulting BMI score to 0 (may underestimate risk if patient is underweight)"

    # Step 3: Determine weight loss percentage
    previous_weight = None
    weight_loss_pct = None
    weight_loss_source = ""

    if weight_loss_pct_override is not None:
        weight_loss_pct = weight_loss_pct_override
        weight_loss_source = "Manual override"
    elif previous_weight_override is not None and current_weight is not None:
        previous_weight = previous_weight_override
        weight_loss_pct = calculate_weight_loss_percentage(previous_weight, current_weight)
        weight_loss_source = f"Calculated from override previous weight ({previous_weight} kg)"
    else:
        # Try to get previous weight from weight history in database
        if len(weight_history) >= 2:
            earliest = weight_history[0]
            latest = weight_history[-1]
            if earliest["weight"] != latest["weight"]:
                previous_weight = earliest["weight"]
                weight_loss_pct = calculate_weight_loss_percentage(previous_weight, current_weight)
                weight_loss_source = f"Calculated from earliest recorded weight ({previous_weight} kg) in EHR"

        # If still no weight loss data, try extracting from clinical text
        if weight_loss_pct is None:
            extracted_pct = extract_weight_loss_pct_from_clinical_text(clinical_text)
            if extracted_pct is not None:
                weight_loss_pct = extracted_pct
                weight_loss_source = "Extracted from clinical documentation"

        # Try to extract previous weight from clinical text
        if weight_loss_pct is None and current_weight is not None:
            extracted_prev_wt = extract_previous_weight_from_clinical_text(clinical_text, current_weight)
            if extracted_prev_wt is not None:
                previous_weight = extracted_prev_wt
                weight_loss_pct = calculate_weight_loss_percentage(previous_weight, current_weight)
                weight_loss_source = f"Previous weight extracted from clinical notes ({previous_weight} kg)"

    # Score weight loss
    if weight_loss_pct is not None:
        weight_loss_score = score_weight_loss(weight_loss_pct)
    else:
        weight_loss_pct = None
        weight_loss_score = 0
        weight_loss_source = "No weight loss data available; defaulting to 0 (may underestimate risk)"

    # Step 4: Assess acute disease effect
    if acute_disease_score_override is not None:
        acute_disease_result = {
            "score": acute_disease_score_override,
            "rationale": "Manual override"
        }
    else:
        acute_disease_result = assess_acute_disease_effect(clinical_text)

    acute_disease_score = acute_disease_result["score"]
    acute_disease_rationale = acute_disease_result["rationale"]

    # Step 5: Calculate total MUST score and risk category
    total_must_score = bmi_score + weight_loss_score + acute_disease_score
    risk_category = classify_must_risk(total_must_score)
    management = get_risk_management(risk_category)

    # Step 6: Output results
    results = {
        "patient_id": patient_id,
        "height_cm": height_cm,
        "current_weight_kg": current_weight,
        "previous_weight_kg": previous_weight,
        "bmi": bmi,
        "bmi_score": bmi_score,
        "bmi_score_source": bmi_source,
        "weight_loss_pct": weight_loss_pct,
        "weight_loss_score": weight_loss_score,
        "weight_loss_data_source": weight_loss_source,
        "acute_disease_score": acute_disease_score,
        "acute_disease_rationale": acute_disease_rationale,
        "total_must_score": total_must_score,
        "risk_category": risk_category,
        "management": management,
    }

    print(json.dumps(results, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Malnutrition Universal Screening Tool (MUST)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--previous_weight", type=float, default=None,
                        help="Override: previous/usual body weight in kg")
    parser.add_argument("--weight_loss_pct", type=float, default=None,
                        help="Override: weight loss percentage (e.g., 9.3 for 9.3%%)")
    parser.add_argument("--acute_disease_score", type=int, default=None, choices=[0, 2],
                        help="Override: acute disease effect score (0 or 2)")
    parser.add_argument("--height", type=float, default=None,
                        help="Override: patient height in cm")
    parser.add_argument("--weight", type=float, default=None,
                        help="Override: patient current weight in kg")
    parser.add_argument("--bmi_score", type=int, default=None, choices=[0, 1, 2],
                        help="Override: BMI component score (0, 1, or 2)")
    args = parser.parse_args()

    asyncio.run(main_async(
        args.patient_id,
        previous_weight_override=args.previous_weight,
        weight_loss_pct_override=args.weight_loss_pct,
        acute_disease_score_override=args.acute_disease_score,
        height_override=args.height,
        weight_override=args.weight,
        bmi_score_override=args.bmi_score
    ))


if __name__ == "__main__":
    main()
