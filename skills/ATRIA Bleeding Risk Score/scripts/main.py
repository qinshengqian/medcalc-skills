#!/usr/bin/env python3
"""
ATRIA Bleeding Risk Score Calculator

Estimates the risk of major bleeding for patients with atrial fibrillation
on warfarin anticoagulation.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def _parse_mcp_result(result) -> list:
    """Parse MCP manager result, which returns JSON string with wrapper [{"sql_id": N, "result": [...]}]."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Extract the 'result' array from the wrapper structure
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and "result" in inner:
            return inner["result"]
    return parsed if isinstance(parsed, list) else []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all relevant patient data from the EHR database."""

    # Get patient demographics (gender, birth_date)
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    patient_rows = _parse_mcp_result(patient_result)
    patient_info = patient_rows[0] if patient_rows else {}

    # Get laboratory results (hemoglobin, eGFR, creatinine)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN ('Hemoglobin', 'eGFR', 'Creatinine')
            ORDER BY report_time DESC
            """
        }
    )
    lab_rows = _parse_mcp_result(lab_result)

    # Get diagnostic records (hypertension, prior hemorrhage)
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    diag_rows = _parse_mcp_result(diag_result)

    # Get admission record for age and past medical history
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, past_medical_history
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY create_time DESC
            LIMIT 1
            """
        }
    )
    admit_rows = _parse_mcp_result(admit_result)
    admit_info = admit_rows[0] if admit_rows else {}

    # Get vital signs (weight) for CrCl fallback
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, height
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )
    vitals_rows = _parse_mcp_result(vitals_result)
    vitals_info = vitals_rows[0] if vitals_rows else {}

    return {
        "patient_info": patient_info,
        "labs": lab_rows,
        "diagnoses": diag_rows,
        "admission": admit_info,
        "vitals": vitals_info
    }


def parse_labs(labs: list) -> dict:
    """Parse laboratory results into a structured dict."""
    parsed = {}
    for lab in labs:
        test_name = lab.get("test_item_name", "")
        test_result = lab.get("test_result", "")
        try:
            parsed[test_name] = float(test_result)
        except (ValueError, TypeError):
            parsed[test_name] = test_result
    return parsed


def determine_anemia(hemoglobin: float, gender: str) -> bool:
    """Determine if anemia criterion is met based on gender-specific thresholds."""
    if gender == "Male":
        return hemoglobin < 13.0
    else:
        return hemoglobin < 12.0


def compute_cockcroft_gault(creatinine_mg_dl: float, age: int, weight_kg: float, gender: str) -> float:
    """Compute creatinine clearance using Cockcroft-Gault formula."""
    if gender == "Female":
        cg = (140 - age) * weight_kg * 1.04 / (72 * creatinine_mg_dl) * 0.85
    else:
        cg = (140 - age) * weight_kg * 1.04 / (72 * creatinine_mg_dl)
    return round(cg, 1)


def determine_severe_renal_disease(egfr: float, crcl: float = None) -> bool:
    """Determine if severe renal disease criterion is met (eGFR <30 or CrCl <30 or dialysis)."""
    if egfr is not None and egfr < 30:
        return True
    if egfr is None and crcl is not None and crcl < 30:
        return True
    return False


def determine_age_ge_75(patient_info: dict, admission: dict) -> bool:
    """Determine if patient is >=75 years old."""
    birth_date = patient_info.get("birth_date")
    if birth_date:
        try:
            if isinstance(birth_date, str):
                birth = datetime.strptime(birth_date, "%Y-%m-%d").date()
            else:
                birth = birth_date
            age = (datetime.now().date() - birth).days // 365
            return age >= 75
        except (ValueError, TypeError):
            pass

    # Fallback: extract age from admission document content
    doc_content = admission.get("document_content", "") or ""
    import re
    age_match = re.search(r'(\d+)-year-old', doc_content)
    if age_match:
        age = int(age_match.group(1))
        return age >= 75

    return False


def _is_denied(text: str, keyword: str) -> bool:
    """Check if a keyword appears in a denial context in the text."""
    import re
    # Look for denial patterns before the keyword within a generous window
    # Denial statements can span long lists, e.g., "Denies X, Y, Z, or keyword"
    denial_patterns = [
        r'den(?:y|ies|ied|ying)\b.{0,200}' + re.escape(keyword),
        r'no\b.{0,80}' + re.escape(keyword),
        r'negative\s+for\b.{0,80}' + re.escape(keyword),
        r'without\b.{0,80}' + re.escape(keyword),
        r'never\s+(?:had\s+)?(?:a\s+)?' + re.escape(keyword),
    ]
    for pattern in denial_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


def determine_prior_hemorrhage(diagnoses: list, admission: dict) -> bool:
    """Determine if patient has any prior hemorrhage diagnosis."""
    hemorrhage_keywords = [
        "hemorrhage", "bleed", "bleeding",
        "gi bleed", "gastrointestinal bleed",
        "intracranial hemorrhage", "ich",
        "cerebral hemorrhage", "subarachnoid hemorrhage",
        "hematoma"
    ]

    # Check diagnostic records
    for diag in diagnoses:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        for keyword in hemorrhage_keywords:
            if keyword in diag_name:
                return True

    # Check past medical history from admission
    pmh = (admission.get("past_medical_history", "") or "").lower()
    for keyword in hemorrhage_keywords:
        if keyword in pmh:
            # Verify this is not a denial
            if not _is_denied(pmh, keyword):
                return True

    return False


def determine_hypertension(diagnoses: list, admission: dict) -> bool:
    """Determine if patient has hypertension history."""
    # Check diagnostic records
    for diag in diagnoses:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        diag_code = (diag.get("diagnosis_code", "") or "")
        if "hypertension" in diag_name or diag_code.startswith("I10"):
            return True

    # Check admission document
    doc_content = (admission.get("document_content", "") or "").lower()
    pmh = (admission.get("past_medical_history", "") or "").lower()
    if "hypertension" in doc_content or "hypertension" in pmh:
        return True

    return False


def calculate_atria_score(
    anemia: bool,
    severe_renal_disease: bool,
    age_ge_75: bool,
    prior_hemorrhage: bool,
    hypertension: bool
) -> dict:
    """Calculate the ATRIA Bleeding Risk Score."""
    score = 0
    components = []

    if anemia:
        score += 3
        components.append("Anemia: +3")
    else:
        components.append("Anemia: 0")

    if severe_renal_disease:
        score += 3
        components.append("Severe Renal Disease: +3")
    else:
        components.append("Severe Renal Disease: 0")

    if age_ge_75:
        score += 2
        components.append("Age >=75: +2")
    else:
        components.append("Age >=75: 0")

    if prior_hemorrhage:
        score += 1
        components.append("Prior Hemorrhage: +1")
    else:
        components.append("Prior Hemorrhage: 0")

    if hypertension:
        score += 1
        components.append("Hypertension: +1")
    else:
        components.append("Hypertension: 0")

    # Risk category
    if score < 4:
        risk_category = "Low risk"
        annual_risk = 0.8
    elif score == 4:
        risk_category = "Intermediate risk"
        annual_risk = 2.6
    else:
        risk_category = "High risk"
        annual_risk = 5.8

    return {
        "score": score,
        "risk_category": risk_category,
        "annual_bleeding_risk_pct": annual_risk,
        "components": components
    }


async def main(patient_id: str):
    """Main function to compute ATRIA Bleeding Risk Score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Retrieve patient data
        data = await get_patient_data(patient_id, manager)

        patient_info = data["patient_info"]
        labs = parse_labs(data["labs"])
        diagnoses = data["diagnoses"]
        admission = data["admission"]
        vitals = data["vitals"]

        gender = patient_info.get("gender", "")

        # Step 2: Determine each ATRIA component
        hemoglobin = labs.get("Hemoglobin")
        egfr = labs.get("eGFR")
        creatinine = labs.get("Creatinine")

        anemia = determine_anemia(hemoglobin, gender) if hemoglobin else False

        # Compute CrCl as fallback when eGFR is not available
        crcl = None
        if egfr is None and creatinine is not None:
            # Get age and weight for Cockcroft-Gault
            age = None
            birth_date = patient_info.get("birth_date")
            if birth_date:
                try:
                    if isinstance(birth_date, str):
                        birth = datetime.strptime(birth_date, "%Y-%m-%d").date()
                    else:
                        birth = birth_date
                    age = (datetime.now().date() - birth).days // 365
                except (ValueError, TypeError):
                    pass
            # Fallback: extract age from admission document content
            if age is None:
                doc_content = admission.get("document_content", "") or ""
                import re
                age_match = re.search(r'(\d+)-year-old', doc_content)
                if age_match:
                    age = int(age_match.group(1))

            # Get weight from vitals
            weight_kg = None
            weight_str = vitals.get("weight", "") or ""
            weight_match = re.search(r'([\d.]+)', weight_str)
            if weight_match:
                weight_kg = float(weight_match.group(1))

            if age is not None and weight_kg is not None and creatinine is not None:
                crcl = compute_cockcroft_gault(creatinine, age, weight_kg, gender)

        severe_renal_disease = determine_severe_renal_disease(egfr, crcl)
        age_ge_75 = determine_age_ge_75(patient_info, admission)
        prior_hemorrhage = determine_prior_hemorrhage(diagnoses, admission)
        hypertension = determine_hypertension(diagnoses, admission)

        # Step 3: Calculate ATRIA score
        result = calculate_atria_score(
            anemia=anemia,
            severe_renal_disease=severe_renal_disease,
            age_ge_75=age_ge_75,
            prior_hemorrhage=prior_hemorrhage,
            hypertension=hypertension
        )

        # Step 4: Output results
        print(f"ATRIA Bleeding Risk Score for patient {patient_id}:")
        print(f"  Hemoglobin: {hemoglobin} g/dL ({gender})")
        if egfr is not None:
            print(f"  eGFR: {egfr} mL/min/1.73m2")
        elif crcl is not None:
            print(f"  eGFR: Not available (CrCl by Cockcroft-Gault: {crcl} mL/min used as surrogate)")
        else:
            print(f"  eGFR: Not available")
        print(f"  Age >=75: {age_ge_75}")
        print(f"  Prior Hemorrhage: {prior_hemorrhage}")
        print(f"  Hypertension: {hypertension}")
        print()
        print(f"  Components:")
        for comp in result["components"]:
            print(f"    {comp}")
        print()
        print(f"  ATRIA Score = {result['score']} ({result['risk_category']})")
        print(f"  Estimated Annual Major Bleeding Risk: ~{result['annual_bleeding_risk_pct']}%")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ATRIA Bleeding Risk Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))