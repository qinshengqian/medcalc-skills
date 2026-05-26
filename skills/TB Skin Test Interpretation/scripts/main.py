#!/usr/bin/env python3
"""
TB Skin Test (PPD/TST) Interpretation Calculator

Interprets tuberculin skin test results based on induration measurement
and patient risk category per CDC/ATS guidelines.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_patient_info(manager: MCPManager, patient_id: str) -> dict:
    """Query patient information from EHR."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.patient_name, pi.gender, pi.birth_date,
                   ar.chief_complaints, ar.present_illness, ar.past_medical_history,
                   ar.personal_history, ar.initial_diagnosis, ar.admission_diagnosis
            FROM patient_information pi
            LEFT JOIN admission_record ar ON pi.patient_id = ar.patient_id
            WHERE pi.patient_id = '{patient_id}'
            ORDER BY ar.admission_time DESC
            LIMIT 1
            """
        },
    )
    # Parse the result - format is [{"sql_id": 0, "result": [...data...]}]
    wrapper = json.loads(result)
    if isinstance(wrapper, list) and len(wrapper) > 0:
        inner = wrapper[0]
        if isinstance(inner, dict) and "result" in inner:
            rows = inner["result"]
            if rows:
                return rows[0]
    elif isinstance(wrapper, dict) and "result" in wrapper:
        rows = wrapper["result"]
        if rows:
            return rows[0]
    elif isinstance(wrapper, list) and len(wrapper) > 0 and isinstance(wrapper[0], dict) and "patient_id" in wrapper[0]:
        return wrapper[0]
    return {}


async def query_lab_results(manager: MCPManager, patient_id: str) -> list:
    """Query PPD/TST lab results from EHR."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, abnormal_flag, reference_range, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%PPD%'
                 OR test_item_name ILIKE '%tuberculin%'
                 OR test_item_name ILIKE '%TST%'
                 OR test_item_name ILIKE '%induration%')
            ORDER BY report_time ASC
            """
        },
    )
    # Parse the result - format is [{"sql_id": 0, "result": [...data...]}]
    wrapper = json.loads(result)
    if isinstance(wrapper, list) and len(wrapper) > 0:
        inner = wrapper[0]
        if isinstance(inner, dict) and "result" in inner:
            return inner["result"]
    elif isinstance(wrapper, dict) and "result" in wrapper:
        return wrapper["result"]
    elif isinstance(wrapper, list) and len(wrapper) > 0 and isinstance(wrapper[0], dict) and "test_item_name" in wrapper[0]:
        return wrapper
    return []


async def query_diagnostics(manager: MCPManager, patient_id: str) -> list:
    """Query diagnostic records for TB-related diagnoses."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            AND (diagnosis_name ILIKE '%tubercul%'
                 OR diagnosis_name ILIKE '%TB%'
                 OR diagnosis_name ILIKE '%PPD%'
                 OR diagnosis_name ILIKE '%tuberculin%')
            ORDER BY diagnosis_time DESC
            """
        },
    )
    # Parse the result - format is [{"sql_id": 0, "result": [...data...]}]
    wrapper = json.loads(result)
    if isinstance(wrapper, list) and len(wrapper) > 0:
        inner = wrapper[0]
        if isinstance(inner, dict) and "result" in inner:
            return inner["result"]
    elif isinstance(wrapper, dict) and "result" in wrapper:
        return wrapper["result"]
    elif isinstance(wrapper, list) and len(wrapper) > 0 and isinstance(wrapper[0], dict) and "diagnosis_name" in wrapper[0]:
        return wrapper
    return []


def determine_risk_category(patient_data: dict) -> tuple:
    """
    Determine the patient's risk category based on clinical history.
    
    Returns:
        (risk_category_name, threshold_mm, risk_factors_found)
    """
    risk_factors = []
    is_high_risk = False
    is_moderate_risk = False

    # Combine all text fields for analysis
    text_fields = []
    for key in ["present_illness", "past_medical_history", "personal_history",
                "chief_complaints", "initial_diagnosis", "admission_diagnosis"]:
        val = patient_data.get(key)
        if val:
            text_fields.append(val.lower())
    combined_text = " ".join(text_fields)

    # --- High Risk (≥5 mm) ---
    # 1. Recent close contact with infectious TB
    if any(phrase in combined_text for phrase in [
        "close contact", "household contact", "recent contact", "contact with",
        "exposure to tuberculosis", "exposure to tb",
        "recent close household exposure"
    ]):
        is_high_risk = True
        risk_factors.append("Recent close contact with infectious TB")

    # 2. Fibrotic changes on CXR consistent with prior TB
    if any(phrase in combined_text for phrase in [
        "fibrotic", "prior tb", "old tb", "previous tb"
    ]):
        is_high_risk = True
        risk_factors.append("Fibrotic changes on CXR consistent with prior TB")

    # 3. Organ transplant or immunosuppressed (check for negative phrasing first)
    immunosuppressed_phrases = [
        "organ transplant", "immunosuppressed", "immunocompromised",
        "prednisone", "immunosuppressive", "tnf-alpha", "biologic"
    ]
    immunosuppressed_negatives = [
        "not immunocompromised", "no immunocompromised", "not immunosuppressed",
        "no organ transplant", "not on immunosuppressive", "no history of organ transplant",
        "no immunosuppressive"
    ]
    has_negative = any(neg in combined_text for neg in immunosuppressed_negatives)
    has_positive = any(phrase in combined_text for phrase in immunosuppressed_phrases)
    # Only flag if there's a positive mention without a corresponding negation
    if has_positive and not has_negative:
        is_high_risk = True
        risk_factors.append("Immunosuppressed/organ transplant")
    elif has_positive and has_negative:
        pass  # Negated - skip
    # Also check if explicitly stated as immunosuppressed without negation
    elif any(phrase in combined_text for phrase in ["is immunocompromised", "is immunosuppressed", "on immunosuppressive"]):
        is_high_risk = True
        risk_factors.append("Immunosuppressed/organ transplant")

    # 4. HIV infection
    if any(phrase in combined_text for phrase in ["hiv"]):
        # But check for negative
        if "no hiv" in combined_text or "hiv negative" in combined_text or "no known hiv" in combined_text:
            pass  # Not HIV positive
        else:
            is_high_risk = True
            risk_factors.append("HIV infection")

    if is_high_risk:
        return ("high_risk_5mm", 5, risk_factors)

    # --- Moderate Risk (≥10 mm) ---
    # 1. Recent immigrant from high-prevalence country
    if any(phrase in combined_text for phrase in [
        "immigrant", "high-prevalence country", "high prevalence country",
        "endemic area"
    ]):
        is_moderate_risk = True
        risk_factors.append("Recent immigrant from high-prevalence country")

    # 2. Injection drug user
    if any(phrase in combined_text for phrase in [
        "injection drug", "iv drug", "intravenous drug"
    ]):
        is_moderate_risk = True
        risk_factors.append("Injection drug user")

    # 3. Resident/employee of high-risk congregate settings
    if any(phrase in combined_text for phrase in [
        "congregate", "correctional", "nursing home", "homeless shelter",
        "prison", "jail"
    ]):
        is_moderate_risk = True
        risk_factors.append("Resident/employee of high-risk congregate setting")

    # 4. Mycobacteriology lab personnel
    if any(phrase in combined_text for phrase in [
        "mycobacteriology laboratory", "lab personnel"
    ]):
        is_moderate_risk = True
        risk_factors.append("Mycobacteriology laboratory personnel")

    # 5. Clinical conditions (silicosis, diabetes, CRF, etc.)
    if any(phrase in combined_text for phrase in [
        "silicosis", "diabetes mellitus", "chronic renal failure",
        "hemodialysis", "leukemia", "lymphoma", "gastrectomy",
        "jejunoileal bypass", "head and neck cancer"
    ]):
        is_moderate_risk = True
        risk_factors.append("Clinical condition associated with increased TB risk")

    # 6. Children <4 years or exposed to high-risk adults
    if any(phrase in combined_text for phrase in [
        "child", "pediatric", "infant"
    ]):
        is_moderate_risk = True
        risk_factors.append("Child <4 years or exposed to high-risk adult")

    if is_moderate_risk:
        return ("moderate_risk_10mm", 10, risk_factors)

    # --- Low Risk (≥15 mm) ---
    return ("low_risk_15mm", 15, risk_factors if risk_factors else ["No identified risk factors"])


def interpret_tst(induration_mm: float, threshold_mm: int, is_recent_contact: bool = False) -> dict:
    """
    Interpret the TST result based on induration and threshold.
    
    Args:
        induration_mm: The measured induration in millimeters
        threshold_mm: The positivity threshold based on risk category
        is_recent_contact: Whether the patient is a recent TB contact
    
    Returns:
        Dictionary with interpretation results
    """
    is_positive = induration_mm >= threshold_mm
    
    result = "Positive" if is_positive else "Negative"
    
    window_period_note = ""
    if not is_positive and is_recent_contact:
        window_period_note = (
            "IMPORTANT: This patient is a recent contact of infectious TB. "
            "A negative TST within 8-10 weeks of exposure should be repeated "
            "after the window period, as conversion may occur. "
            "If repeat testing is positive, this indicates recent LTBI infection (conversion)."
        )
    
    return {
        "induration_mm": induration_mm,
        "threshold_mm": threshold_mm,
        "result": result,
        "window_period_note": window_period_note
    }


async def main():
    parser = argparse.ArgumentParser(description="TB Skin Test Interpretation Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    
    patient_id = args.patient_id
    
    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Query patient data
        patient_data = await query_patient_info(manager, patient_id)
        lab_results = await query_lab_results(manager, patient_id)
        diagnostics = await query_diagnostics(manager, patient_id)
        
        if not patient_data:
            print(f"ERROR: Patient {patient_id} not found.")
            sys.exit(1)
        
        print(f"Patient: {patient_data.get('patient_name', 'Unknown')} ({patient_data.get('gender', 'Unknown')})")
        print(f"Patient ID: {patient_id}")
        print()
        
        # Determine risk category
        risk_category, threshold_mm, risk_factors = determine_risk_category(patient_data)
        
        # Check if recent contact (for window period note)
        combined_text = " ".join([
            str(patient_data.get(k, "")).lower()
            for k in ["present_illness", "chief_complaints", "admission_diagnosis"]
        ])
        is_recent_contact = any(phrase in combined_text for phrase in [
            "close contact", "household contact", "recent contact",
            "exposure to tuberculosis", "exposure to tb",
            "recent close household exposure"
        ])
        
        print("=== Risk Category Assessment ===")
        print(f"Risk Category: {risk_category}")
        print(f"Positivity Threshold: ≥{threshold_mm} mm")
        print(f"Risk Factors Identified:")
        for factor in risk_factors:
            print(f"  - {factor}")
        print()
        
        # Process PPD results
        if not lab_results:
            print("ERROR: No PPD/TST results found for this patient.")
            sys.exit(1)
        
        print("=== TST/PPD Results & Interpretation ===")
        for i, lab in enumerate(lab_results):
            test_name = lab.get("test_item_name", "Unknown")
            test_result = lab.get("test_result", "")
            try:
                induration = float(test_result)
            except (ValueError, TypeError):
                print(f"  Test: {test_name} - Result: {test_result} (could not parse induration)")
                continue
            
            interpretation = interpret_tst(induration, threshold_mm, is_recent_contact)
            
            print(f"  Test #{i+1}: {test_name}")
            print(f"    Induration: {induration} mm")
            print(f"    Threshold: ≥{threshold_mm} mm (for {risk_category})")
            print(f"    Interpretation: {interpretation['result']}")
            if interpretation["window_period_note"]:
                print(f"    Note: {interpretation['window_period_note']}")
            print()
        
        # Print diagnostic context
        if diagnostics:
            print("=== Related Diagnoses ===")
            for diag in diagnostics:
                print(f"  - {diag.get('diagnosis_name', 'Unknown')} ({diag.get('diagnosis_time', 'Unknown date')})")
            print()
        
        # Summary
        first_result = lab_results[0]
        try:
            first_induration = float(first_result.get("test_result", ""))
        except (ValueError, TypeError):
            first_induration = None
        
        if first_induration is not None:
            first_interpretation = interpret_tst(first_induration, threshold_mm, is_recent_contact)
            print("=== SUMMARY ===")
            print(f"Patient: {patient_data.get('patient_name', 'Unknown')}")
            print(f"Risk Category: {risk_category} (threshold: ≥{threshold_mm} mm)")
            print(f"Baseline Induration: {first_induration} mm")
            print(f"Result: {first_interpretation['result']}")
            if first_interpretation['window_period_note']:
                print(f"IMPORTANT: {first_interpretation['window_period_note']}")
            if len(lab_results) > 1:
                print()
                print("Note: Multiple PPD results found. See detailed results above.")
                # If there's a second result, check for conversion
                if len(lab_results) >= 2:
                    try:
                        second_induration = float(lab_results[1].get("test_result", ""))
                        if first_induration < threshold_mm and second_induration >= threshold_mm:
                            print(f"CONVERSION DETECTED: Baseline {first_induration} mm → Repeat {second_induration} mm")
                            print("This is consistent with recent LTBI infection.")
                    except (ValueError, TypeError):
                        pass
    
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())