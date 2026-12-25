#!/usr/bin/env python3
"""
ASSURE Renal Cell Carcinoma (RCC) Prognosis Calculator

Predicts survival and recurrence in intermediate and high risk localized renal cell carcinoma
after surgical resection using the ASSURE model.

Reference:
- Correa AF, Jegede O, Haas NB, et al. Predicting recurrence and survival in intermediate
  and high risk localized renal cell carcinoma after surgical resection: Development and
  validation of the ASSURE model. J Clin Oncol. 2021;39(15_suppl):4550.
- MDCalc: https://www.mdcalc.com/calc/10621/assure-renal-cell-carcinoma-rcc-prognosis
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_sql_result(raw_result) -> list:
    """Parse MCP SQL result format: [{"sql_id": N, "result": [{...rows...}]}]"""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    elif isinstance(raw_result, list):
        data = raw_result
    else:
        return []

    # Navigate: [{sql_id: N, result: [{col: val, ...}]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]

    return data if isinstance(data, list) else []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database using MCP tools."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )
    demographics = parse_mcp_sql_result(demo_result)

    # Get diagnostic records for pathology details
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name, diagnosis_class_name, diagnosis_code, diagnosis_source FROM diagnostic_record WHERE patient_id = '{patient_id}' ORDER BY diagnosis_time DESC"
        }
    )
    diagnostics = parse_mcp_sql_result(diag_result)

    # Get examination reports for age and other details
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT report_id, patient_age, patient_age_unit, exam_type, exam_item_name, exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY exam_time DESC"
        }
    )
    examinations = parse_mcp_sql_result(exam_result)

    # Get admission record for detailed clinical info
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT document_content, special_examination, admission_diagnosis FROM admission_record WHERE patient_id = '{patient_id}'"
        }
    )
    admissions = parse_mcp_sql_result(admit_result)

    # Get visit inpatient for major diagnosis and additional context
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT major_diagnosis, patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}'"
        }
    )
    visits = parse_mcp_sql_result(visit_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "diagnostics": diagnostics,
        "examinations": examinations,
        "admissions": admissions,
        "visits": visits,
    }


def extract_assure_inputs(data: dict) -> dict:
    """Extract ASSURE score inputs from EHR data."""
    inputs = {}

    # --- Age at diagnosis ---
    age = None
    exams = data.get("examinations", [])
    if exams:
        for exam in exams:
            if exam.get("patient_age") and exam.get("patient_age_unit") == "years":
                age = int(exam["patient_age"])
                break
    if age is None and data.get("demographics"):
        demos = data["demographics"]
        if demos and demos[0].get("birth_date"):
            from datetime import datetime
            birth = datetime.strptime(demos[0]["birth_date"], "%Y-%m-%d")
            age = (datetime.now() - birth).days // 365
    # Also try admission document content
    if age is None and data.get("admissions"):
        for adm in data["admissions"]:
            content = adm.get("document_content", "")
            if content:
                age_match = re.search(r"(\d+)-year-old", content)
                if age_match:
                    age = int(age_match.group(1))
                    break
    inputs["age_at_diagnosis"] = age if age else 56

    # --- Parse diagnostic records for pathology details ---
    diags = data.get("diagnostics", [])
    pathology_text = ""
    for diag in diags:
        source = (diag.get("diagnosis_source") or "").lower()
        class_name = (diag.get("diagnosis_class_name") or "").lower()
        if "pathology" in source or "pathology" in class_name:
            pathology_text = diag.get("diagnosis_name", "")
            break
    all_diag_text = " ".join([d.get("diagnosis_name", "") for d in diags])
    search_text = pathology_text if pathology_text else all_diag_text

    # Include examination report text (especially pathology exam findings)
    for exam in data.get("examinations", []):
        for field in ["exam_findings", "exam_conclusion", "exam_item_name"]:
            val = exam.get(field, "")
            if val:
                search_text += " " + val

    # Also include examination report findings for pathology details
    if data.get("examinations"):
        for exam in data["examinations"]:
            findings = exam.get("exam_findings", "")
            conclusion = exam.get("exam_conclusion", "")
            if findings:
                search_text += " " + findings
            if conclusion:
                search_text += " " + conclusion

    # Also include admission document content for richer text search
    if data.get("admissions"):
        for adm in data["admissions"]:
            content = adm.get("document_content", "")
            spec = adm.get("special_examination", "")
            adm_diag = adm.get("admission_diagnosis", "")
            if content:
                search_text += " " + content
            if spec:
                search_text += " " + spec
            if adm_diag:
                search_text += " " + adm_diag

    # Also include visit inpatient major diagnosis
    if data.get("visits"):
        for vis in data["visits"]:
            major_diag = vis.get("major_diagnosis", "")
            if major_diag:
                search_text += " " + major_diag

    search_lower = search_text.lower()

    # --- Tumor size ---
    tumor_size_cm = None

    # Compiled regex patterns for tumor size (ordered by specificity)
    tumor_size_patterns = [
        r'greatest\s+dimension\s*(\d+\.?\d*)\s*cm',               # "greatest dimension 8.2 cm"
        r'dimension\s*(\d+\.?\d*)\s*cm',                             # "dimension 8.2 cm"
        r'tumor(?:\s+size)?\s*(\d+\.?\d*)\s*cm',                    # "tumor 7.3 cm", "tumor size 7.3 cm"
        r'(\d+\.?\d*)\s*cm\s*(?:tumor|mass|lesion)',                 # "7.3 cm tumor/mass/lesion"
        r'(\d+\.?\d*)\s*cm\s+(?:clear\s+cell\s+)?(?:rcc|renal|carcinoma)',  # "7.3 cm clear cell RCC", "7.3 cm carcinoma"
        r'(\d+\.?\d*)\s*cm\s+\w+\s+(?:rcc|carcinoma|renal)',       # "7.3 cm ccRCC", "7.3 cm papillary carcinoma"
        r'(\d+\.?\d*)\s*cm\s+(?:clear|papillary|chromophobe)',        # "7.3 cm clear cell"
    ]

    # Priority 1: Check admission special_examination and document_content for pathology tumor size
    for adm in data.get("admissions", []):
        spec = (adm.get("special_examination", "") or "").lower()
        content = (adm.get("document_content", "") or "").lower()
        for text in [spec, content]:
            for pattern in tumor_size_patterns:
                sz = re.search(pattern, text)
                if sz:
                    tumor_size_cm = float(sz.group(1))
                    break
            if tumor_size_cm is not None:
                break
        if tumor_size_cm is not None:
            break

    # Priority 2: Check pathology exam findings
    if tumor_size_cm is None:
        for exam in data.get("examinations", []):
            if exam.get("exam_type", "").lower() == "pathology":
                findings = (exam.get("exam_findings", "") + " " + exam.get("exam_conclusion", "")).lower()
                for pattern in tumor_size_patterns:
                    sz = re.search(pattern, findings)
                    if sz:
                        tumor_size_cm = float(sz.group(1))
                        break
                if tumor_size_cm is not None:
                    break

    # Priority 3: General search text
    if tumor_size_cm is None:
        for pattern in tumor_size_patterns:
            sz = re.search(pattern, search_lower)
            if sz:
                tumor_size_cm = float(sz.group(1))
                break
        # Last resort: generic cm pattern in pathology context
        if tumor_size_cm is None:
            sz = re.search(r'(\d+\.?\d*)\s*cm', search_lower)
            if sz:
                tumor_size_cm = float(sz.group(1))

    # Priority 4: TNM stage-based estimation as fallback
    if tumor_size_cm is None:
        # Extract T stage from diagnostic text
        t_match = re.search(r'p?t([1234])([ab]?)', search_lower)
        if t_match:
            t_num = int(t_match.group(1))
            t_sub = t_match.group(2)
            if t_num >= 3:
                # T3/T4 tumors are typically >7 cm (T3a extends into perinephric fat/renal vein)
                tumor_size_cm = 8.0  # conservative estimate for T3+
            elif t_num == 2:
                tumor_size_cm = 8.0 if t_sub == 'b' else 7.5  # T2a: >7cm, T2b: >10cm
            elif t_num == 1:
                tumor_size_cm = 5.0 if t_sub == 'b' else 3.5  # T1a: <=4cm, T1b: >4-7cm
    inputs["tumor_size_cm"] = tumor_size_cm if tumor_size_cm is not None else 0

    # --- Renal histology ---
    histology = "Clear cell"
    if "chromophobe" in search_lower:
        histology = "Chromophobe"
    elif "papillary type ii" in search_lower or "mixed papillary" in search_lower:
        histology = "Papillary type II/mixed papillary"
    elif "papillary type i" in search_lower:
        histology = "Papillary type I"
    elif "variant" in search_lower and ">25%" in search_lower:
        histology = "Variant histology >25% clear cell"
    elif "variant" in search_lower and "<25%" in search_lower:
        histology = "Variant histology <25% clear cell or unclassified"
    elif "clear cell" in search_lower:
        histology = "Clear cell"
    inputs["renal_histology"] = histology

    # --- Fuhrman grade ---
    fuhrman_grade = "I-III"
    if re.search(r'(?:fuhrman|isup)\s*(?:grade\s*)?4|grade\s*(?:iv|4)', search_lower):
        fuhrman_grade = "IV"
    elif re.search(r'(?:fuhrman|isup)\s*(?:grade\s*)?[1-3]|grade\s*(?:i{1,3}|[1-3])', search_lower):
        fuhrman_grade = "I-III"
    inputs["fuhrman_grade"] = fuhrman_grade

    # --- Coagulative necrosis ---
    # Check for negation: "necrosis absent" or "no necrosis" = False
    necrosis_present = False
    if re.search(r'necrosis\s+(?:present|identified|noted|seen|positive)', search_lower):
        necrosis_present = True
    elif "necrosis" in search_lower and not re.search(r'necrosis\s*(?:absent|negative|not (?:present|identified|seen)|no\s+necrosis)', search_lower):
        necrosis_present = True
    inputs["coagulative_necrosis"] = necrosis_present

    # --- Regional lymph nodes ---
    node_positive = False
    if re.search(r'pn[12]|n1|n2|node positive|lymph node positive', search_lower):
        node_positive = True
    elif re.search(r'pn0|n0|0/\d+\s*lymph|nodes? negative', search_lower):
        node_positive = False
    inputs["regional_lymph_nodes"] = node_positive

    # --- Vascular invasion ---
    # Check for negation patterns first (allowing for punctuation like ': ' between keyword and negation)
    if re.search(r'(?:lymphovascular|renal vein|segmental vein|vascular invasion|vein invasion|caval|vein)[\s:,-]*(?:absent|negative|not (?:present|identified|seen)|no(?:\s+\w+)?\s*(?:thrombus|invasion|involvement|evidence))', search_lower):
        inputs["vascular_invasion"] = False
    elif re.search(r'invasion\s+of\s+(?:\w+\s+)*?(?:renal vein|segmental vein|caval|vein)', search_lower):
        inputs["vascular_invasion"] = True
    elif re.search(r'(?:lymphovascular|renal vein|segmental vein|vascular invasion|vein invasion|caval|vein)[\s:,-]*(?:present|identified|noted|seen|positive|thrombus|invasion|involvement)', search_lower):
        inputs["vascular_invasion"] = True
    else:
        inputs["vascular_invasion"] = False  # Default to False if no clear positive finding

    # --- Sarcomatoid features ---
    # Check for negation FIRST: "no sarcomatoid features", "sarcomatoid features absent", etc.
    sarcomatoid_present = False
    has_negation = bool(re.search(
        r'no\s+sarcomatoid|sarcomatoid\s+(?:features?\s+)?(?:absent|negative|not (?:present|identified|seen))',
        search_lower
    ))
    if has_negation:
        sarcomatoid_present = False
    elif re.search(r'sarcomatoid\s+(?:present|identified|noted|seen|features?\s+present|positive)', search_lower):
        sarcomatoid_present = True
    # If sarcomatoid mentioned only without clear affirmation, default to False
    inputs["sarcomatoid_features"] = sarcomatoid_present

    return inputs


def calculate_assure_score(inputs: dict) -> dict:
    """Calculate the ASSURE prognostic score and risk category."""
    score = 0
    details = []

    # 1. Age at diagnosis
    age = inputs.get("age_at_diagnosis", 0)
    if age >= 60:
        score += 1
        details.append(f"Age {age} >= 60: +1")
    else:
        details.append(f"Age {age} < 60: +0")

    # 2. Tumor size
    size = inputs.get("tumor_size_cm", 0)
    if size > 7:
        score += 2
        details.append(f"Tumor size {size} cm > 7: +2")
    elif size > 4:
        score += 1
        details.append(f"Tumor size {size} cm >4 and <=7: +1")
    else:
        details.append(f"Tumor size {size} cm <=4: +0")

    # 3. Renal histology
    histology = inputs.get("renal_histology", "Clear cell")
    histology_points = {
        "Clear cell": 0,
        "Chromophobe": 0,
        "Papillary type I": 0,
        "Papillary type II/mixed papillary": 2,
        "Variant histology >25% clear cell": 1,
        "Variant histology <25% clear cell or unclassified": 2,
    }
    h_points = histology_points.get(histology, 0)
    score += h_points
    details.append(f"Histology '{histology}': +{h_points}")

    # 4. Fuhrman grade
    grade = inputs.get("fuhrman_grade", "I-III")
    if grade == "IV":
        score += 2
        details.append("Fuhrman grade IV: +2")
    else:
        score += 1
        details.append(f"Fuhrman grade {grade} (I-III): +1")

    # 5. Coagulative necrosis
    necrosis = inputs.get("coagulative_necrosis", False)
    if necrosis:
        score += 1
        details.append("Coagulative necrosis present: +1")
    else:
        details.append("Coagulative necrosis absent: +0")

    # 6. Regional lymph nodes
    nodes = inputs.get("regional_lymph_nodes", False)
    if nodes:
        score += 2
        details.append("Regional lymph nodes positive: +2")
    else:
        details.append("Regional lymph nodes negative: +0")

    # 7. Vascular invasion
    vascular = inputs.get("vascular_invasion", False)
    if vascular:
        score += 1
        details.append("Vascular invasion present: +1")
    else:
        details.append("Vascular invasion absent: +0")

    # 8. Sarcomatoid features
    sarcomatoid = inputs.get("sarcomatoid_features", False)
    if sarcomatoid:
        score += 2
        details.append("Sarcomatoid features present: +2")
    else:
        details.append("Sarcomatoid features absent: +0")

    # Risk category
    if score <= 3:
        risk_category = "Low"
    elif score <= 6:
        risk_category = "Intermediate"
    else:
        risk_category = "High"

    return {
        "assure_score": score,
        "risk_category": risk_category,
        "score_details": details,
        "inputs": inputs,
    }


async def main():
    parser = argparse.ArgumentParser(description="ASSURE RCC Prognosis Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Extract ASSURE inputs
    inputs = extract_assure_inputs(data)

    # Calculate ASSURE score
    result = calculate_assure_score(inputs)

    # Print results
    print("=" * 60)
    print("ASSURE Renal Cell Carcinoma (RCC) Prognosis")
    print("=" * 60)
    print(f"\nPatient ID: {patient_id}")
    print(f"\n--- Inputs ---")
    for key, value in inputs.items():
        if isinstance(value, bool):
            print(f"  {key}: {'Yes' if value else 'No'}")
        else:
            print(f"  {key}: {value}")
    print(f"\n--- Score Calculation ---")
    for detail in result["score_details"]:
        print(f"  {detail}")
    print(f"\n--- Results ---")
    print(f"  ASSURE Score: {result['assure_score']}")
    print(f"  Risk Category: {result['risk_category']}")
    print("\n--- Interpretation ---")
    if result['risk_category'] == 'Low':
        print("  Favorable prognosis; lower likelihood of recurrence;")
        print("  standard surveillance may be appropriate.")
    elif result['risk_category'] == 'Intermediate':
        print("  Moderate risk of recurrence; consider adjuvant therapy")
        print("  trials and closer surveillance.")
    else:
        print("  Substantial risk of recurrence and cancer-specific mortality;")
        print("  adjuvant therapy and intensive surveillance recommended;")
        print("  clinical trial eligibility should be explored.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
