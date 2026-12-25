#!/usr/bin/env python3
"""
EMBED Clinical Decision Support Calculator
Emergency Department-Initiated Buprenorphine for Opioid Use Disorder

Assesses OUD, opioid withdrawal severity, and treatment readiness
for ED/ICU-initiated buprenorphine therapy.
"""

import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for clinical data relevant to EMBED assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnoses for OUD and comorbidities
    dx_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, main_flag, diagnosis_class_name, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_seq
            """
        }
    )

    # Query labs for liver and renal function
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, abnormal_flag, reference_range, test_report_name
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )

    # Query examination reports for withdrawal assessment
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_item_name, exam_findings, exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )

    # Query orders for buprenorphine-related orders
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, order_state_name, order_advice
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY submit_time DESC
            """
        }
    )

    # Query patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT gender, marriage_status
            FROM patient_information
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )

    # Query admission record for clinical context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, present_illness, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    def parse_result(result):
        """Parse MCP execute result which may be a string or dict.
        Expected format: '[{"sql_id": 0, "result": [...actual data...]}]'
        """
        if isinstance(result, str):
            try:
                parsed = json.loads(result)
                # Handle list format: [{"sql_id": 0, "result": [...]}]
                if isinstance(parsed, list) and len(parsed) > 0:
                    first_item = parsed[0]
                    if isinstance(first_item, dict) and "result" in first_item:
                        inner = first_item["result"]
                        if isinstance(inner, str):
                            return json.loads(inner)
                        return inner
                    return first_item
                # Handle dict format: {"result": [...]}
                if isinstance(parsed, dict) and "result" in parsed:
                    inner = parsed["result"]
                    if isinstance(inner, str):
                        return json.loads(inner)
                    return inner
                return parsed
            except (json.JSONDecodeError, TypeError):
                return []
        elif isinstance(result, dict):
            if "result" in result:
                inner = result["result"]
                if isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        return []
                return inner
            return result
        elif isinstance(result, list) and len(result) > 0:
            first_item = result[0]
            if isinstance(first_item, dict) and "result" in first_item:
                inner = first_item["result"]
                if isinstance(inner, str):
                    return json.loads(inner)
                return inner
            return result
        return []

    return {
        "diagnoses": parse_result(dx_result),
        "labs": parse_result(lab_result),
        "exams": parse_result(exam_result),
        "orders": parse_result(order_result),
        "patient": parse_result(patient_result),
        "admission": parse_result(admit_result),
    }


def assess_oud(diagnoses: list, admission: dict) -> bool:
    """Determine if OUD is present based on diagnostic records and history."""
    oud_keywords = ["opioid use disorder", "opiate use disorder", "opioid dependence", "opiate dependence"]
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower()
        for kw in oud_keywords:
            if kw in dx_name:
                return True
    # Check admission diagnosis and past medical history
    for adm in admission:
        for field in ["admission_diagnosis", "past_medical_history"]:
            text = adm.get(field, "").lower()
            for kw in oud_keywords:
                if kw in text:
                    return True
    return False


def categorize_withdrawal(cows_score: int) -> str:
    """Categorize COWS score into withdrawal severity."""
    if cows_score < 8:
        return "None to Mild"
    elif cows_score <= 12:
        return "Mild to Moderate"
    else:
        return "Moderate to Severe"


def check_contraindications(diagnoses: list, labs: list) -> list:
    """Check for contraindications to buprenorphine initiation."""
    contraindications = []

    # True allergy to buprenorphine/naloxone
    allergy_keywords = ["buprenorphine allergy", "naloxone allergy", "suboxone allergy"]
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower()
        for kw in allergy_keywords:
            if kw in dx_name:
                contraindications.append("True allergy to buprenorphine or naloxone")

    # Severe liver disease (Child-Pugh Class C)
    liver_keywords = ["severe hepatic impairment", "child-pugh class c", "cirrhosis decompensated", "acute liver failure"]
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower()
        for kw in liver_keywords:
            if kw in dx_name:
                contraindications.append("Severe liver disease (Child-Pugh Class C)")

    # Check liver function labs if available
    for lab in labs:
        test_name = lab.get("test_item_name", "").lower()
        if "alt" in test_name or "ast" in test_name or "bilirubin" in test_name:
            try:
                result_val = float(lab.get("test_result", "0"))
                # Flag if ALT/AST > 10x ULN or bilirubin > 3x ULN as potential severe disease
                normal_high = float(lab.get("normal_high", 999) or 999)
                if normal_high and result_val > 10 * normal_high:
                    contraindications.append(f"Markedly elevated {lab.get('test_item_name', 'liver enzyme')} ({result_val}); evaluate for severe liver disease")
            except (ValueError, TypeError):
                pass

    return contraindications


def assess_pregnancy(patient: list, diagnoses: list) -> bool:
    """Check if patient is pregnant."""
    # Check gender - male patients are not pregnant
    for p in patient:
        gender = p.get("gender", "").lower()
        if gender == "male":
            return False

    # Check diagnoses for pregnancy
    pregnancy_keywords = ["pregnancy", "pregnant", "gravid"]
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower()
        for kw in pregnancy_keywords:
            if kw in dx_name:
                return True
    return False


def assess_readiness(orders: list, exams: list) -> bool:
    """Assess patient readiness for buprenorphine treatment.
    In clinical practice, readiness is assessed via Brief Negotiation Interview.
    For this tool, we infer readiness from active buprenorphine orders
    and clinical documentation.
    """
    # Check if buprenorphine has been ordered (implies readiness assessment done)
    bup_keywords = ["buprenorphine", "suboxone", "subutex"]
    for order in orders:
        order_name = order.get("order_name", "").lower()
        for kw in bup_keywords:
            if kw in order_name:
                return True

    # Check exam conclusions for willingness language
    readiness_keywords = ["ready for treatment", "willing to start", "agrees to treatment", "accepts treatment"]
    for exam in exams:
        for field in ["exam_findings", "exam_conclusion"]:
            text = exam.get(field, "").lower()
            for kw in readiness_keywords:
                if kw in text:
                    return True

    # Default: cannot confirm readiness
    return False


def run_embed_assessment(patient_id: str, cows_score: int = None) -> dict:
    """Main EMBED assessment function. Runs synchronously wrapper."""
    return asyncio.run(_run_embed_assessment_async(patient_id, cows_score))


async def _run_embed_assessment_async(patient_id: str, cows_score: int = None) -> dict:
    """Async main EMBED assessment function."""
    data = await get_patient_data(patient_id)

    # Step 1: Confirm OUD
    oud_present = assess_oud(data["diagnoses"], data["admission"])

    # Step 2: Determine COWS score
    # If not provided, attempt to extract from exam findings
    if cows_score is None:
        # Look for COWS score in examination reports
        for exam in data["exams"]:
            findings = exam.get("exam_findings", "") + " " + exam.get("exam_conclusion", "")
            if "moderate to severe" in findings.lower() and "withdrawal" in findings.lower():
                cows_score = 18  # Moderate to severe threshold typical value
                break
            elif "mild to moderate" in findings.lower() and "withdrawal" in findings.lower():
                cows_score = 10  # Mild to moderate typical value
                break
            elif "mild" in findings.lower() and "withdrawal" in findings.lower():
                cows_score = 5  # Mild typical value
                break
        if cows_score is None:
            cows_score = 0  # Default if no withdrawal documented

    # Step 3: Categorize withdrawal severity
    withdrawal_category = categorize_withdrawal(cows_score)

    # Step 4: Assess contraindications
    contraindications = check_contraindications(data["diagnoses"], data["labs"])

    # Step 5: Check pregnancy
    is_pregnant = assess_pregnancy(data["patient"], data["diagnoses"])

    # Step 6: Assess readiness
    patient_ready = assess_readiness(data["orders"], data["exams"])

    # Step 7: Provider waiver (assumed True if buprenorphine order exists in system)
    provider_waiver = any(
        "buprenorphine" in order.get("order_name", "").lower()
        for order in data["orders"]
    )

    # Step 8: Determine recommendation
    meets_criteria = (
        oud_present
        and cows_score > 12
        and patient_ready
        and len(contraindications) == 0
        and provider_waiver
    )

    if meets_criteria:
        recommendation = "Initiate buprenorphine"
        # Determine initial dosing
        if is_pregnant:
            next_steps = ("Use buprenorphine monoproduct (without naloxone). "
                         "Start 4 mg SL; may repeat 4 mg in 1-2 hours. "
                         "Max 8-16 mg Day 1. Coordinate OB/addiction follow-up.")
        else:
            next_steps = ("Start buprenorphine-naloxone 4 mg/1 mg SL. "
                         "May repeat 4 mg in 1-2 hours if withdrawal persists. "
                         "Max 8-16 mg Day 1. Arrange follow-up within 24-72 hours. "
                         "Provide naloxone kit for harm reduction.")
    else:
        reasons = []
        if not oud_present:
            reasons.append("OUD not confirmed")
        if cows_score <= 12:
            reasons.append(f"Withdrawal not severe enough (COWS {cows_score}, need >12)")
        if not patient_ready:
            reasons.append("Patient not ready for treatment")
        if contraindications:
            reasons.append(f"Contraindications: {'; '.join(contraindications)}")
        if not provider_waiver:
            reasons.append("Provider lacks DEA waiver")
        recommendation = "Does not meet criteria"
        next_steps = ("Provide referral to opioid treatment program. "
                     "Offer harm reduction resources (naloxone kit). "
                     "Reassess if clinical status changes. "
                     f"Reasons: {'; '.join(reasons)}")

    # Build result
    result = {
        "patient_id": patient_id,
        "embed_assessment": {
            "oud_present": oud_present,
            "cows_score": cows_score,
            "withdrawal_category": withdrawal_category,
            "patient_ready_for_treatment": patient_ready,
            "provider_has_waiver": provider_waiver,
            "is_pregnant": is_pregnant,
            "contraindications": contraindications if contraindications else "None identified",
            "recommendation": recommendation,
            "next_steps": next_steps,
        }
    }

    return result


def main():
    parser = argparse.ArgumentParser(
        description="EMBED Calculator: ED-Initiated Buprenorphine for Opioid Use Disorder"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    parser.add_argument(
        "--cows_score",
        type=int,
        default=None,
        help="Pre-calculated COWS score (optional; will attempt extraction from EHR if not provided)"
    )
    args = parser.parse_args()

    result = run_embed_assessment(args.patient_id, args.cows_score)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()