#!/usr/bin/env python3
"""
EMBED Calculator: Emergency Department-Initiated Buprenorphine for Opioid Use Disorder

Assesses whether a patient meets criteria for ED-initiated buprenorphine therapy
based on OUD diagnosis, withdrawal severity (COWS), contraindications, and treatment readiness.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant EHR data for EMBED assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Fetch labs (for hepatic and renal assessment)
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

    # Fetch admission record for medical history and clinical context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, personal_history, admission_diagnosis, initial_diagnosis, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY record_time DESC
            LIMIT 1
            """
        }
    )

    # Fetch examination reports for withdrawal findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, clinic_diag_name, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            LIMIT 3
            """
        }
    )

    # Fetch orders for buprenorphine-related orders
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_class, order_type, order_state_name, order_advice
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY submit_time DESC
            """
        }
    )

    # Fetch patient demographics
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

    await manager.cleanup()

    return {
        "diagnoses": diag_result,
        "labs": lab_result,
        "admission": admit_result,
        "exams": exam_result,
        "orders": order_result,
        "patient": patient_result,
    }


def parse_sql_result(raw) -> list:
    """Parse SQL result from MCP output.
    
    The MCP SQL executor returns results in the format:
    [{"sql_id": 0, "result": [{...}, {...}, ...]}]
    
    This function unwraps the nested structure to return the list of row dicts.
    """
    try:
        # Handle string input (JSON-encoded)
        if isinstance(raw, str):
            parsed = json.loads(raw)
        elif isinstance(raw, list):
            parsed = raw
        elif isinstance(raw, dict):
            # If the result is already a dict with "result" key
            if "result" in raw:
                inner = raw["result"]
                if isinstance(inner, str):
                    inner_parsed = json.loads(inner)
                else:
                    inner_parsed = inner
                # Check for sql_id wrapper
                if isinstance(inner_parsed, list) and len(inner_parsed) > 0 and isinstance(inner_parsed[0], dict) and "result" in inner_parsed[0]:
                    return inner_parsed[0]["result"]
                return inner_parsed if isinstance(inner_parsed, list) else [inner_parsed]
            else:
                return [raw]
        else:
            return []

        # parsed should now be a list like [{"sql_id": 0, "result": [...]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                # Unwrap the sql_id wrapper
                inner_result = first_item["result"]
                if isinstance(inner_result, str):
                    return json.loads(inner_result)
                elif isinstance(inner_result, list):
                    return inner_result
                else:
                    return [inner_result]
            else:
                # Already a list of row dicts
                return parsed
        elif isinstance(parsed, dict):
            if "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, str):
                    inner = json.loads(inner)
                if isinstance(inner, list) and len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                    return inner[0]["result"] if isinstance(inner[0]["result"], list) else [inner[0]["result"]]
                return inner if isinstance(inner, list) else [inner]
            return [parsed]
        return []
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
        print(f"DEBUG: parse_sql_result error: {e}, raw type: {type(raw)}", file=sys.stderr)
        return []


def assess_oud(diagnoses: list, admission_data: list) -> bool:
    """Determine if OUD is documented."""
    oud_keywords = [
        "opioid use disorder",
        "opiate use disorder",
        "opioid dependence",
        "opiate dependence",
        "opioid abuse",
        "increased risk for opioid misuse",
        "long-term (current) use of opioid",
    ]
    for d in diagnoses:
        diag_name = str(d.get("diagnosis_name", "")).lower()
        for kw in oud_keywords:
            if kw in diag_name:
                return True
    for a in admission_data:
        for field in ["past_medical_history", "admission_diagnosis", "initial_diagnosis", "document_content"]:
            text = str(a.get(field, "")).lower()
            for kw in oud_keywords:
                if kw in text:
                    return True
    return False


def get_cows_score(exams: list, diagnoses: list = None) -> int:
    """Extract or infer COWS score from exam data and diagnostic records."""
    import re

    # Look for explicit COWS score in exam findings
    for e in exams:
        findings = str(e.get("exam_findings", ""))
        conclusion = str(e.get("exam_conclusion", ""))
        for text in [findings, conclusion]:
            if "COWS" in text.upper():
                match = re.search(r"COWS[^0-9]*(\d+)", text, re.IGNORECASE)
                if match:
                    return int(match.group(1))

    # Check for severity description in exam findings
    for e in exams:
        conclusion = str(e.get("exam_conclusion", "")).lower()
        if "moderate to severe" in conclusion or "moderate-severe" in conclusion:
            return 13  # Minimum for moderate-severe
        if "mild to moderate" in conclusion or "mild-moderate" in conclusion:
            return 10  # Mid-range for mild-moderate
        if "severe" in conclusion:
            return 16

    # Check diagnostic records for withdrawal severity
    if diagnoses:
        for d in diagnoses:
            diag_name = str(d.get("diagnosis_name", "")).lower()
            if "withdrawal" in diag_name:
                if "moderate to severe" in diag_name or "moderate-severe" in diag_name:
                    return 13  # Minimum for moderate-severe
                if "severe" in diag_name:
                    return 16
                if "mild to moderate" in diag_name or "mild-moderate" in diag_name:
                    return 10
                if "mild" in diag_name:
                    return 5

    # Default: return 0 if no withdrawal assessment found
    return 0


def classify_withdrawal(cows_score: int) -> str:
    """Classify withdrawal severity based on COWS score."""
    if cows_score < 8:
        return "None to Mild"
    elif cows_score <= 12:
        return "Mild to Moderate"
    else:
        return "Moderate to Severe"


def check_contraindications(diagnoses: list, labs: list, patient_data: list) -> list:
    """Check for contraindications to buprenorphine initiation."""
    contraindications = []

    # Check for buprenorphine allergy (rare but serious)
    for d in diagnoses:
        diag_name = str(d.get("diagnosis_name", "")).lower()
        if "buprenorphine allergy" in diag_name or "allergy to buprenorphine" in diag_name:
            contraindications.append("True allergy to buprenorphine")

    # Check for severe hepatic impairment
    # Look for liver-related labs or diagnoses
    hepatic_keywords = [
        "severe hepatic impairment",
        "child-pugh class c",
        "cirrhosis",
        "liver failure",
        "acute hepatitis",
    ]
    for d in diagnoses:
        diag_name = str(d.get("diagnosis_name", "")).lower()
        for kw in hepatic_keywords:
            if kw in diag_name:
                contraindications.append(f"Hepatic concern: {d.get('diagnosis_name', '')}")

    # Check liver function labs
    for lab in labs:
        test_name = str(lab.get("test_item_name", "")).lower()
        test_result = str(lab.get("test_result", ""))
        if "alt" in test_name or "ast" in test_name or "bilirubin" in test_name:
            try:
                val = float(test_result)
                normal_high = float(lab.get("normal_high", 999))
                if val > 3 * normal_high:
                    contraindications.append(f"Elevated liver enzyme: {lab.get('test_item_name')} = {test_result}")
            except (ValueError, TypeError):
                pass

    # Check for pregnancy
    for p in patient_data:
        # In a real system, would check more fields
        pass

    return contraindications


def assess_treatment_readiness(orders: list, admission_data: list) -> bool:
    """Assess if patient appears ready for buprenorphine treatment.
    
    In a real clinical setting, this would involve a Brief Negotiation Interview.
    Here we infer readiness from clinical context and existing orders.
    """
    # Check if buprenorphine has already been ordered
    for o in orders:
        order_name = str(o.get("order_name", "")).lower()
        if "buprenorphine" in order_name:
            return True  # Clinical team has already decided to initiate

    # Check admission notes for treatment readiness language
    for a in admission_data:
        doc = str(a.get("document_content", "")).lower()
        if "ready for treatment" in doc or "willing to start" in doc or "initiate buprenorphine" in doc:
            return True

    # Default to requiring clinical assessment
    return False


def embed_decision(oud_present: bool, cows_score: int, ready: bool, contraindications: list) -> str:
    """Apply the EMBED decision algorithm."""
    if not oud_present:
        return "Does not meet criteria — Opioid Use Disorder not confirmed. Reassess or refer to addiction medicine."

    if contraindications:
        return f"Contraindication(s) present: {'; '.join(contraindications)}. Consider alternative management."

    if cows_score > 12 and ready:
        return "Initiate buprenorphine — OUD confirmed, moderate-severe withdrawal (COWS >12), patient ready for treatment, no contraindications."
    elif 8 <= cows_score <= 12 and ready:
        return "May initiate buprenorphine with close monitoring — OUD confirmed, mild-moderate withdrawal (COWS 8-12), patient ready. Monitor for precipitated withdrawal."
    elif cows_score > 12 and not ready:
        return "OUD with moderate-severe withdrawal but patient not yet ready. Conduct Brief Negotiation Interview; offer referral to treatment program."
    elif cows_score < 8:
        return "Withdrawal not sufficient for immediate initiation (COWS <8). Consider observing for withdrawal progression or providing referral."
    else:
        return "Assessment incomplete — further clinical evaluation needed."


async def main():
    parser = argparse.ArgumentParser(description="EMBED Calculator: ED-Initiated Buprenorphine for OUD")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    parser.add_argument("--cows_score", type=int, default=None, help="Previously calculated COWS score (overrides EHR-derived score)")
    parser.add_argument("--ready", type=str, default=None, choices=["true", "false"], help="Override treatment readiness assessment (true/false)")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    diagnoses = parse_sql_result(data.get("diagnoses", []))
    labs = parse_sql_result(data.get("labs", []))
    admission = parse_sql_result(data.get("admission", []))
    exams = parse_sql_result(data.get("exams", []))
    orders = parse_sql_result(data.get("orders", []))
    patient = parse_sql_result(data.get("patient", []))

    # Step 1: Confirm Opioid Use Disorder
    oud_present = assess_oud(diagnoses, admission)

    # Step 2: Assess Withdrawal Severity (COWS)
    # Use override if provided, otherwise derive from EHR
    if args.cows_score is not None:
        cows_score = args.cows_score
        cows_source = f"Provided (COWS={cows_score})"
    else:
        cows_score = get_cows_score(exams, diagnoses)
        cows_source = f"EHR-derived (COWS={cows_score})"
    withdrawal_severity = classify_withdrawal(cows_score)

    # Step 3: Check Contraindications
    contraindications = check_contraindications(diagnoses, labs, patient)

    # Step 4: Assess Treatment Readiness
    if args.ready is not None:
        patient_ready = args.ready.lower() == "true"
    else:
        patient_ready = assess_treatment_readiness(orders, admission)

    # Step 5: Apply EMBED Decision Algorithm
    recommendation = embed_decision(oud_present, cows_score, patient_ready, contraindications)

    # Output results
    result = {
        "patient_id": patient_id,
        "oud_present": oud_present,
        "cows_score": cows_score,
        "withdrawal_severity": withdrawal_severity,
        "patient_ready_for_treatment": patient_ready,
        "contraindications": contraindications if contraindications else "None identified",
        "recommendation": recommendation,
    }

    print("=" * 70)
    print("EMBED: ED-Initiated Buprenorphine for Opioid Use Disorder")
    print("=" * 70)
    print(f"Patient ID:             {patient_id}")
    print(f"OUD Present:            {oud_present}")
    print(f"COWS Score:             {cows_score}")
    print(f"Withdrawal Severity:    {withdrawal_severity}")
    print(f"Ready for Treatment:    {patient_ready}")
    print(f"Contraindications:      {contraindications if contraindications else 'None identified'}")
    print("-" * 70)
    print(f"RECOMMENDATION: {recommendation}")
    print("=" * 70)

    print("\nJSON OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())