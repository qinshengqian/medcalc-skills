#!/usr/bin/env python3
"""
Preoperative Mortality Predictor (PMP) Score Calculator

Predicts risk of perioperative mortality in general surgery patients
using 16 objective preoperative variables.

Reference: Vaid S, Bell T, Grimm R, et al. Perm J. 2012;16(4):10-17.
"""

import os
import argparse
import asyncio
import json
import re
from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP SQL result into a list of dicts.
    
    The MCP SQL executor returns format:
    [{"sql_id": 0, "result": [{row1}, {row2}, ...]}]
    """
    data = result
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []
    
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            return [rows] if isinstance(rows, dict) else []
        return data
    
    if isinstance(data, dict):
        if "result" in data:
            rows = data["result"]
            if isinstance(rows, list):
                return rows
            return [rows] if isinstance(rows, dict) else []
        return [data]
    
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR tables."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission_record for clinical narratives
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, inpatient_no, document_content, past_medical_history,
                   present_illness, physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC LIMIT 1
            """
        }
    )
    admissions = parse_mcp_result(admission_result)

    # Query diagnostic_record for diagnoses
    diagnosis_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )
    diagnoses = parse_mcp_result(diagnosis_result)

    # Query vital_signs for BMI calculation
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight, systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 1
            """
        }
    )
    vitals = parse_mcp_result(vitals_result)

    # Query laboratory_result
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, abnormal_flag, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        }
    )
    labs = parse_mcp_result(lab_result)

    # Query examination_report for age fallback
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 1
            """
        }
    )
    exams = parse_mcp_result(exam_result)

    await manager.cleanup()

    return {
        "admissions": admissions,
        "diagnoses": diagnoses,
        "vitals": vitals,
        "labs": labs,
        "exams": exams
    }


def parse_pmh_denials(past_medical_history: str) -> set:
    """Parse past_medical_history to extract denied conditions.
    
    Format is typically semicolon-separated entries like:
    'Type 2 diabetes (insulin-treated); hypertension on medication; mild COPD; 
    no CAD/CHF/stroke/TIA; no CKD requiring dialysis; no chronic liver disease; 
    no bleeding disorder; no disseminated cancer; no chronic steroids; BMI <30.'
    
    Returns a set of denied condition strings (lowercase).
    """
    denied = set()
    if not past_medical_history:
        return denied
    
    # Split by semicolons
    entries = past_medical_history.split(';')
    for entry in entries:
        entry = entry.strip().lower().rstrip('.')
        # Check if this entry starts with 'no ' or 'no '
        if entry.startswith('no '):
            denied_text = entry[3:].strip()  # Remove 'no ' prefix
            # Also handle slash-separated abbreviations like CAD/CHF/stroke/TIA
            for part in re.split(r'[/]', denied_text):
                part = part.strip()
                if part:
                    denied.add(part)
            denied.add(denied_text)  # Add the full phrase too
    
    return denied


def parse_doc_content_denials(doc_content: str) -> set:
    """Parse document_content to extract denied conditions.
    
    Looks for patterns like 'No history of X, Y, or Z.' and 'No X.'
    Returns a set of denied condition strings (lowercase).
    """
    denied = set()
    if not doc_content:
        return denied
    
    # Pattern: 'No history of X, Y, ... or Z.' or 'No X, Y, ... or Z.'
    # Match phrases starting with 'no' followed by conditions list
    denial_patterns = [
        r'no\s+history\s+of\s+([\w\s,/%<>-]+?)(?:\.\s)',
        r'no\s+([\w\s,/%<>-]+?)(?:\.\s)',
    ]
    
    for pattern in denial_patterns:
        for match in re.finditer(pattern, doc_content):
            denied_text = match.group(1).strip().lower()
            # Split on commas, 'or', and slashes
            parts = re.split(r',|\bor\b|/', denied_text)
            for part in parts:
                part = part.strip()
                if part and len(part) > 1:
                    denied.add(part)
            denied.add(denied_text)  # Add full phrase too
    
    return denied


def is_condition_denied(keyword: str, denied_set: set) -> bool:
    """Check if a condition keyword is in the denied set."""
    keyword_lower = keyword.lower()
    for denied in denied_set:
        if keyword_lower in denied or denied in keyword_lower:
            return True
    return False


def extract_pmp_variables(data: dict, age: int = None) -> dict:
    """Extract PMP Score input variables from EHR data."""
    admissions = data.get("admissions", [])
    diagnoses = data.get("diagnoses", [])
    vitals = data.get("vitals", [])
    labs = data.get("labs", [])
    exams = data.get("exams", [])

    # Build diagnosis name list and code list from diagnostic_record
    dx_names = []
    dx_codes = []
    for d in diagnoses:
        name = str(d.get("diagnosis_name", "")).lower()
        code = str(d.get("diagnosis_code", "")).lower()
        dx_names.append(name)
        dx_codes.append(code)

    # Parse admission document content
    doc_content = ""
    past_medical_history = ""
    admission_diagnosis = ""
    inpatient_no = ""
    if admissions:
        adm = admissions[0]
        doc_content = str(adm.get("document_content", "")).lower()
        past_medical_history = str(adm.get("past_medical_history", "")).lower()
        admission_diagnosis = str(adm.get("admission_diagnosis", "")).lower()
        inpatient_no = str(adm.get("inpatient_no", "")).lower()

    # Build denial sets from both PMH and document content
    pmh_denials = parse_pmh_denials(past_medical_history)
    doc_denials = parse_doc_content_denials(doc_content)
    all_denials = pmh_denials | doc_denials

    # === PMP Variable Extraction ===

    # 1. Inpatient status
    inpatient = True  # default assumption
    if "outp" in inpatient_no:
        inpatient = False
    if "outpatient" in doc_content:
        inpatient = False

    # 2. Sepsis
    sepsis = any("sepsis" in dx or "septic" in dx for dx in dx_names)
    # Don't check text for sepsis if it's in denials

    # 3. Poor functional status (total assistance for all ADLs)
    poor_functional_status = any(
        "total assistance" in dx or "bedbound" in dx or "fully dependent" in dx
        for dx in dx_names
    )
    # If patient is independent in ADLs, override
    if "independent adls" in doc_content or "independent in adl" in doc_content:
        poor_functional_status = False

    # 4. Disseminated cancer
    disseminated_cancer = any("disseminated cancer" in dx or "metastatic" in dx for dx in dx_names)
    if not disseminated_cancer and not is_condition_denied("disseminated cancer", all_denials):
        # Only check text if not in denials
        if "disseminated cancer" in doc_content and not is_condition_denied("disseminated cancer", all_denials):
            disseminated_cancer = True
        if "metastatic" in doc_content and not is_condition_denied("metastatic", all_denials):
            disseminated_cancer = True

    # 5. Age
    if age is None:
        age_match = re.search(r'(\d+)[\s-]year[s]?[\s-]old', doc_content)
        if age_match:
            age = int(age_match.group(1))
        else:
            if exams:
                exam_age = exams[0].get("patient_age")
                if exam_age is not None:
                    try:
                        age = int(exam_age)
                    except (ValueError, TypeError):
                        pass
        if age is None:
            age = 70

    # 6. Cardiac comorbidity
    # Definition: Dyspnea + CHF history, past MI or angina, PAD, hypertension requiring medication
    cardiac_comorbidity = False
    # Check hypertension in diagnoses (confirmed condition)
    if any("hypertension" in dx for dx in dx_names):
        cardiac_comorbidity = True
    # Check hypertension on medication in PMH (not denied)
    if "hypertension on medication" in past_medical_history:
        cardiac_comorbidity = True
    # Check other cardiac conditions in diagnoses
    cardiac_dx_keywords = ["congestive heart failure", "myocardial infarction", "angina",
                          "peripheral artery disease", "coronary artery disease", "ischemic heart disease"]
    for kw in cardiac_dx_keywords:
        if any(kw in dx for dx in dx_names):
            cardiac_comorbidity = True
            break
    # Check CAD/CHF in denials - if denied and not in diagnoses, don't count
    # (But hypertension is still in diagnoses, so it still counts)

    # 7. Pulmonary comorbidity: ventilator, COPD, pneumonia
    pulmonary_comorbidity = any("copd" in dx or "chronic obstructive pulmonary" in dx for dx in dx_names)
    if not pulmonary_comorbidity and not is_condition_denied("copd", all_denials):
        if "copd" in past_medical_history and not past_medical_history.strip().startswith("no"):
            pulmonary_comorbidity = True

    # 8. Renal comorbidity: dialysis, renal failure
    renal_comorbidity = any("dialysis" in dx or "renal failure" in dx or "esrd" in dx for dx in dx_names)
    if not renal_comorbidity and not is_condition_denied("dialysis", all_denials):
        if "dialysis" in doc_content and not is_condition_denied("dialysis", all_denials):
            renal_comorbidity = True

    # 9. Liver comorbidity: ascites, esophageal varices
    liver_comorbidity = any("ascites" in dx or "esophageal varices" in dx or "cirrhosis" in dx for dx in dx_names)
    if not liver_comorbidity and not is_condition_denied("chronic liver disease", all_denials):
        if "ascites" in doc_content or "esophageal varices" in doc_content:
            if not is_condition_denied("ascites", all_denials) and not is_condition_denied("esophageal varices", all_denials):
                liver_comorbidity = True

    # 10. Steroids for chronic condition
    steroids = any("steroid" in dx for dx in dx_names)
    if not steroids and not is_condition_denied("chronic steroid", all_denials):
        if "chronic steroid" in doc_content:
            steroids = True

    # 11. Weight loss >10% in last 6 months
    weight_loss = any("weight loss" in dx for dx in dx_names)
    if not weight_loss and not is_condition_denied("weight loss", all_denials):
        if "weight loss" in doc_content and not is_condition_denied("weight loss", all_denials):
            weight_loss = True

    # 12. Bleeding disorder
    bleeding_disorder = any("bleeding disorder" in dx or "coagulopath" in dx for dx in dx_names)
    if not bleeding_disorder and not is_condition_denied("bleeding disorder", all_denials):
        if "bleeding disorder" in doc_content:
            bleeding_disorder = True

    # 13. DNR status
    dnr = False
    if "code status: full" in doc_content:
        dnr = False
    elif "dnr" in doc_content or "do not resuscitate" in doc_content:
        dnr = True

    # 14. Obesity (BMI >= 30)
    obesity = False
    bmi = None
    if vitals:
        try:
            height_m = float(vitals[0].get("height", 0)) / 100
            weight_kg = float(vitals[0].get("weight", 0))
            if height_m > 0:
                bmi = weight_kg / (height_m ** 2)
                obesity = bmi >= 30
        except (ValueError, ZeroDivisionError, TypeError):
            pass
    # Check diagnostic_record for obesity diagnosis
    if not obesity:
        obesity = any("obesity" in dx for dx in dx_names)
    # Check PMH and document content for obesity mention
    if not obesity:
        if "obesity" in past_medical_history and not is_condition_denied("obesity", all_denials):
            obesity = True
        if "obesity" in doc_content and not is_condition_denied("obesity", all_denials):
            obesity = True
    # Explicit BMI < 30 statement overrides
    if "bmi <30" in doc_content or "bmi below 30" in doc_content:
        obesity = False

    return {
        "inpatient": inpatient,
        "sepsis": sepsis,
        "poor_functional_status": poor_functional_status,
        "disseminated_cancer": disseminated_cancer,
        "age": age,
        "cardiac_comorbidity": cardiac_comorbidity,
        "pulmonary_comorbidity": pulmonary_comorbidity,
        "renal_comorbidity": renal_comorbidity,
        "liver_comorbidity": liver_comorbidity,
        "steroids": steroids,
        "weight_loss": weight_loss,
        "bleeding_disorder": bleeding_disorder,
        "dnr": dnr,
        "obesity": obesity
    }


def calculate_pmp_score(variables: dict) -> tuple:
    """Calculate the PMP Score based on extracted variables."""
    score = 0.0
    details = []

    # Inpatient
    if variables["inpatient"]:
        score += 6
        details.append("Inpatient: +6")
    else:
        details.append("Inpatient: No (0)")

    # Sepsis
    if variables["sepsis"]:
        score += 4
        details.append("Sepsis: +4")
    else:
        details.append("Sepsis: No (0)")

    # Poor functional status
    if variables["poor_functional_status"]:
        score += 3
        details.append("Poor functional status: +3")
    else:
        details.append("Poor functional status: No (0)")

    # Disseminated cancer
    if variables["disseminated_cancer"]:
        score += 1
        details.append("Disseminated cancer: +1")
    else:
        details.append("Disseminated cancer: No (0)")

    # Age
    age = variables["age"]
    if age < 65:
        age_pts = 0
    elif 65 <= age <= 69:
        age_pts = 0.5
    elif 70 <= age <= 79:
        age_pts = 1
    else:
        age_pts = 2
    score += age_pts
    details.append(f"Age {age}: +{age_pts}")

    # Cardiac comorbidity
    if variables["cardiac_comorbidity"]:
        score += 5
        details.append("Cardiac comorbidity: +5")
    else:
        details.append("Cardiac comorbidity: No (0)")

    # Pulmonary comorbidity
    if variables["pulmonary_comorbidity"]:
        score += 3
        details.append("Pulmonary comorbidity: +3")
    else:
        details.append("Pulmonary comorbidity: No (0)")

    # Renal comorbidity
    if variables["renal_comorbidity"]:
        score += 1
        details.append("Renal comorbidity: +1")
    else:
        details.append("Renal comorbidity: No (0)")

    # Liver comorbidity
    if variables["liver_comorbidity"]:
        score += 1
        details.append("Liver comorbidity: +1")
    else:
        details.append("Liver comorbidity: No (0)")

    # Steroids
    if variables["steroids"]:
        score += 1
        details.append("Steroids for chronic condition: +1")
    else:
        details.append("Steroids for chronic condition: No (0)")

    # Weight loss
    if variables["weight_loss"]:
        score += 1
        details.append("Weight loss >10%: +1")
    else:
        details.append("Weight loss >10%: No (0)")

    # Bleeding disorder
    if variables["bleeding_disorder"]:
        score += 1
        details.append("Bleeding disorder: +1")
    else:
        details.append("Bleeding disorder: No (0)")

    # DNR status
    if variables["dnr"]:
        score += 1
        details.append("DNR status: +1")
    else:
        details.append("DNR status: No (0)")

    # Obesity
    if variables["obesity"]:
        score -= 1
        details.append("Obesity: -1")
    else:
        details.append("Obesity: No (0)")

    return score, details


async def main(patient_id: str):
    """Main function to compute PMP Score for a given patient."""
    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Extract PMP variables
    variables = extract_pmp_variables(data)

    # Calculate PMP Score
    pmp_score, details = calculate_pmp_score(variables)

    # Output results
    print("=" * 60)
    print("Preoperative Mortality Predictor (PMP) Score")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"\nScoring Breakdown:")
    for detail in details:
        print(f"  {detail}")
    print(f"\nPMP Score: {pmp_score}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Preoperative Mortality Predictor (PMP) Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
