#!/usr/bin/env python3
"""
Pediatric Trauma BIG Score Calculator

Calculates the BIG Score for pediatric trauma patients (<18 years) using:
  BIG Score = Base Deficit + (15 × INR) + 2 × (15 − GCS)

References:
  Borgman MA et al. Pediatric trauma BIG score: predicting mortality in children
  after traumatic injury. Pediatrics. 2011;127(4):e892-e897.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse MCP SQL query results, handling the nested [{sql_id, result}] format."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw_result

    # Handle the nested [{"sql_id": 0, "result": [...]}] format
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            return []
        # Already a flat list of rows
        return parsed
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query the EHR database for patient demographics, labs, and exam data."""

    # Query patient age
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_name, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    age_data = parse_sql_result(age_result)

    # Query laboratory results for base deficit and INR
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag, critical_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%base deficit%'
                   OR test_item_name ILIKE '%base excess%'
                   OR test_item_name ILIKE '%INR%'
                   OR test_item_name ILIKE '%international normalized ratio%'
                   OR test_item_name ILIKE '%prothrombin%')
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY report_time DESC
            """
        },
    )
    lab_data = parse_sql_result(lab_result)

    # Query examination reports for GCS-related findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name, patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY report_time DESC
            LIMIT 5
            """
        },
    )
    exam_data = parse_sql_result(exam_result)

    # Query admission record for GCS-related findings
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, document_content, chief_complaints, present_illness
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY admission_time DESC
            LIMIT 3
            """
        },
    )
    admit_data = parse_sql_result(admit_result)

    return {
        "patient_info": age_data,
        "labs": lab_data,
        "exams": exam_data,
        "admission": admit_data,
    }


def extract_age(data: dict) -> float | None:
    """Extract patient age from exam data, patient info, or birth_date."""
    # Try from exam data first (often has patient_age field)
    if data.get("exams"):
        for exam in data["exams"]:
            if exam.get("patient_age") is not None:
                try:
                    age = float(exam["patient_age"])
                except (ValueError, TypeError):
                    continue
                age_unit = exam.get("patient_age_unit", "years")
                if age_unit and "year" in age_unit.lower():
                    return age
                elif age_unit and "month" in age_unit.lower():
                    return age / 12.0

    # Try from patient_info using birth_date
    if data.get("patient_info"):
        for info in data["patient_info"]:
            birth_date = info.get("birth_date")
            if birth_date:
                try:
                    from datetime import datetime, date
                    if isinstance(birth_date, str):
                        bd = datetime.strptime(birth_date[:10], "%Y-%m-%d").date()
                    elif isinstance(birth_date, date):
                        bd = birth_date
                    else:
                        continue
                    today = date.today()
                    return (today - bd).days / 365.25
                except (ValueError, TypeError):
                    continue
    return None


def extract_base_deficit(data: dict) -> float | None:
    """Extract base deficit value from laboratory results."""
    if not data.get("labs"):
        return None

    for lab in data["labs"]:
        test_name = (lab.get("test_item_name") or "").lower()
        if "base deficit" in test_name or "base excess" in test_name:
            try:
                val = float(lab["test_result"])
                # Base excess may be negative; base deficit is typically positive
                # If the value is labeled as "base excess" and is negative, convert to deficit
                if "base excess" in test_name and val < 0:
                    return abs(val)
                return val
            except (ValueError, TypeError):
                continue
    return None


def extract_inr(data: dict) -> float | None:
    """Extract INR value from laboratory results."""
    if not data.get("labs"):
        return None

    for lab in data["labs"]:
        test_name = (lab.get("test_item_name") or "").lower()
        if "inr" in test_name or "international normalized ratio" in test_name:
            try:
                return float(lab["test_result"])
            except (ValueError, TypeError):
                continue
    return None


def extract_gcs_from_clinical_text(text: str) -> int | None:
    """Attempt to infer GCS from clinical text descriptions."""
    if not text:
        return None
    text_lower = text.lower()

    # Check for explicit GCS mention
    import re
    gcs_pattern = re.compile(r'gcs\s*[:=]?\s*(\d{1,2})', re.IGNORECASE)
    match = gcs_pattern.search(text)
    if match:
        gcs_val = int(match.group(1))
        if 3 <= gcs_val <= 15:
            return gcs_val

    # Try to infer from component descriptions
    eye_score = None
    verbal_score = None
    motor_score = None

    # Eye opening
    if any(p in text_lower for p in ["spontaneous eye opening", "spontaneously opens eyes", "eyes open spontaneously"]):
        eye_score = 4
    elif any(p in text_lower for p in ["opens eyes to voice", "eyes open to voice", "eye opening to voice"]):
        eye_score = 3
    elif any(p in text_lower for p in ["opens eyes to pain", "eyes open to pain", "eye opening to pain"]):
        eye_score = 2
    elif any(p in text_lower for p in ["no eye opening", "eyes closed"]):
        eye_score = 1

    # Verbal response
    if any(p in text_lower for p in ["oriented", "alert and oriented"]):
        verbal_score = 5
    elif any(p in text_lower for p in ["confused speech", "confused", "disoriented"]):
        verbal_score = 4
    elif any(p in text_lower for p in ["inappropriate words"]):
        verbal_score = 3
    elif any(p in text_lower for p in ["incomprehensible sounds", "incomprehensible"]):
        verbal_score = 2
    elif any(p in text_lower for p in ["no verbal response", "no speech", "intubated"]):
        verbal_score = 1

    # Motor response
    if any(p in text_lower for p in ["follows commands", "obeying commands"]):
        motor_score = 6
    elif any(p in text_lower for p in ["localizes to pain", "localizes pain"]):
        motor_score = 5
    elif any(p in text_lower for p in ["withdrawal", "withdraws to pain"]):
        motor_score = 4
    elif any(p in text_lower for p in ["abnormal flexion", "decorticate"]):
        motor_score = 3
    elif any(p in text_lower for p in ["extension", "decerebrate"]):
        motor_score = 2
    elif any(p in text_lower for p in ["no motor response", "flaccid"]):
        motor_score = 1

    if eye_score is not None and verbal_score is not None and motor_score is not None:
        return eye_score + verbal_score + motor_score
    return None


def calculate_big_score(base_deficit: float, inr: float, gcs: int) -> float:
    """
    Calculate the Pediatric Trauma BIG Score.
    
    Formula: BIG Score = Base Deficit + (15 × INR) + 2 × (15 − GCS)
    """
    return base_deficit + (15 * inr) + 2 * (15 - gcs)


def interpret_big_score(big_score: float) -> str:
    """Interpret the BIG Score in terms of mortality risk."""
    if big_score < 6:
        return "Low mortality risk (<5%); still requires trauma center care"
    elif big_score < 11:
        return "Moderate mortality risk (~10-15%); requires intensive monitoring"
    elif big_score < 16:
        return "Elevated mortality risk (~25-35%); requires aggressive intervention"
    elif big_score < 21:
        return "High mortality risk (~50-65%); immediate aggressive resuscitation"
    elif big_score < 26:
        return "Very high mortality risk (~75-85%); highest priority"
    else:
        return "Extremely high mortality risk (>90%); highest priority"


async def main_async(patient_id: str):
    """Main async function to compute the Pediatric Trauma BIG Score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data from EHR
        data = await query_patient_data(patient_id, manager)

        # Extract age
        age = extract_age(data)

        # Check age eligibility
        if age is not None and age >= 18:
            print(f"Pediatric Trauma BIG Score: Not Applicable")
            print(f"Reason: Patient age is {age} years. The BIG Score is only validated for pediatric patients <18 years old.")
            return

        # Extract base deficit
        base_deficit = extract_base_deficit(data)

        # Extract INR
        inr = extract_inr(data)

        # Extract GCS from clinical text
        gcs = None
        # First try examination reports
        if data.get("exams"):
            for exam in data["exams"]:
                for field in ["exam_findings", "exam_conclusion", "medical_history"]:
                    text = exam.get(field, "")
                    if text:
                        gcs = extract_gcs_from_clinical_text(text)
                        if gcs is not None:
                            break
                if gcs is not None:
                    break
        # If not found, try admission record
        if gcs is None and data.get("admission"):
            for admit in data["admission"]:
                for field in ["physical_examination", "document_content", "chief_complaints", "present_illness"]:
                    text = admit.get(field, "")
                    if text:
                        gcs = extract_gcs_from_clinical_text(text)
                        if gcs is not None:
                            break
                if gcs is not None:
                    break

        # Report missing values
        missing = []
        if base_deficit is None:
            missing.append("Base Deficit")
        if inr is None:
            missing.append("INR")
        if gcs is None:
            missing.append("GCS")

        if missing:
            print(f"Pediatric Trauma BIG Score: Unable to calculate")
            print(f"Reason: Missing required values: {', '.join(missing)}")
            if base_deficit is not None:
                print(f"  Base Deficit: {base_deficit} mEq/L")
            if inr is not None:
                print(f"  INR: {inr}")
            if gcs is not None:
                print(f"  GCS: {gcs}")
            return

        # Calculate BIG Score
        big_score = calculate_big_score(base_deficit, inr, gcs)
        interpretation = interpret_big_score(big_score)

        # Output results
        print(f"=== Pediatric Trauma BIG Score ===")
        print(f"Patient ID: {patient_id}")
        if age is not None:
            print(f"Age: {age} years")
        print(f"Base Deficit: {base_deficit} mEq/L")
        print(f"INR: {inr}")
        print(f"GCS: {gcs}")
        print(f"")
        print(f"Calculation: {base_deficit} + (15 × {inr}) + 2 × (15 − {gcs})")
        print(f"BIG Score: {big_score:.1f}")
        print(f"Interpretation: {interpretation}")

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate the Pediatric Trauma BIG Score for a pediatric trauma patient."
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to look up in the EHR database.",
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
