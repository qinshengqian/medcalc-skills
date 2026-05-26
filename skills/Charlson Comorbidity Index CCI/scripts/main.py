#!/usr/bin/env python3
"""
Charlson Comorbidity Index (CCI) Calculator

Calculates the CCI score for a patient based on their diagnoses (ICD-10 codes)
and age from the EHR database.
"""

import argparse
import asyncio
import json
import math
import os
from mymcp.manager import MCPManager


# CCI comorbidity categories with ICD-10 code ranges and weights
# Based on Quan et al. (2005) coding algorithm for Charlson comorbidities
CCI_COMORBIDITIES = [
    {
        "name": "Myocardial Infarction",
        "weight": 1,
        "icd10_prefixes": ["I21", "I22", "I252"],
        "keywords": ["myocardial infarction", "heart attack", "mi ", "acute mi", "stemi", "nstemi", "q wave infarct"]
    },
    {
        "name": "Congestive Heart Failure",
        "weight": 1,
        "icd10_prefixes": ["I43", "I50", "I099", "I110", "I130", "I132", "I255", "I420", "I425", "I426", "I427", "I428", "I429", "I4A"],
        "keywords": ["congestive heart failure", "heart failure", "chf", "cardiac failure", "ventricular failure"]
    },
    {
        "name": "Peripheral Vascular Disease",
        "weight": 1,
        "icd10_prefixes": ["I70", "I71", "I731", "I738", "I739", "I771", "I790", "I792", "K551", "K558", "K559", "Z958", "Z959"],
        "keywords": ["peripheral vascular disease", "pvd", "peripheral arterial disease", "pad", "arteriosclerosis obliterans", "intermittent claudication", "peripheral artery"]
    },
    {
        "name": "Cerebrovascular Disease",
        "weight": 1,
        "icd10_prefixes": ["G45", "G46", "H340", "I60", "I61", "I62", "I63", "I64", "I65", "I66", "I67", "I68", "I69", "Z8673"],
        "keywords": ["cerebrovascular", "stroke", "cerebral infarct", "tia", "transient ischemic", "cerebral hemorrhage", "hemorrhagic stroke", "cerebrovascular accident", "cva"]
    },
    {
        "name": "Dementia",
        "weight": 1,
        "icd10_prefixes": ["F00", "F01", "F02", "F03", "F051", "G30", "G311"],
        "keywords": ["dementia", "alzheimer", "vascular dementia", "lewy body", "frontotemporal dementia"]
    },
    {
        "name": "Chronic Pulmonary Disease",
        "weight": 1,
        "icd10_prefixes": ["J40", "J41", "J42", "J43", "J44", "J45", "J46", "J47", "J60", "J61", "J62", "J63", "J64", "J65", "J66", "J67", "I278", "I279", "J684", "J701", "J703"],
        "keywords": ["copd", "chronic obstructive pulmonary", "emphysema", "chronic bronchitis", "chronic pulmonary", "pulmonary hypertension"]
    },
    {
        "name": "Connective Tissue Disease",
        "weight": 1,
        "icd10_prefixes": ["M05", "M06", "M315", "M32", "M33", "M34", "M351", "M353", "M360"],
        "keywords": ["rheumatoid arthritis", "lupus", "systemic lupus", "sle", "scleroderma", "connective tissue disease", "polymyositis", "dermatomyositis", "vasculitis"]
    },
    {
        "name": "Peptic Ulcer Disease",
        "weight": 1,
        "icd10_prefixes": ["K25", "K26", "K27", "K28"],
        "keywords": ["peptic ulcer", "gastric ulcer", "duodenal ulcer"]
    },
    {
        "name": "Mild Liver Disease",
        "weight": 1,
        "icd10_prefixes": ["B18", "K700", "K701", "K702", "K703", "K709", "K713", "K714", "K715", "K717", "K73", "K74", "K760", "K762", "K763", "K764", "K768", "K769", "Z944"],
        "keywords": ["chronic hepatitis", "fatty liver", "hepatic steatosis", "liver cirrhosis", "cirrhosis", "hepatitis b", "hepatitis c", "mild liver"]
    },
    {
        "name": "Diabetes without Complications",
        "weight": 1,
        "icd10_prefixes": ["E10", "E11", "E12", "E13", "E14"],
        "keywords": ["diabetes mellitus", "type 2 diabetes", "type 1 diabetes", "type ii diabetes", "type i diabetes", "diabetic"]
    },
    {
        "name": "Diabetes with Chronic Complications",
        "weight": 2,
        "icd10_prefixes": ["E102", "E112", "E122", "E132", "E142", "E103", "E113", "E123", "E133", "E143", "E104", "E114", "E124", "E134", "E144", "E105", "E115", "E125", "E135", "E145", "E107", "E117", "E127", "E137", "E147"],
        "keywords": ["diabetic nephropathy", "diabetic retinopathy", "diabetic neuropathy", "diabetes with complication", "diabetes with end-organ", "diabetic kidney"]
    },
    {
        "name": "Hemiplegia or Paraplegia",
        "weight": 2,
        "icd10_prefixes": ["G041", "G114", "G801", "G802", "G81", "G82", "G830", "G831", "G832", "G833", "G834", "G839"],
        "keywords": ["hemiplegia", "paraplegia", "quadriplegia", "tetraplegia", "paralysis", "hemiparesis", "paraparesis"]
    },
    {
        "name": "Renal Disease",
        "weight": 2,
        "icd10_prefixes": ["I120", "I131", "N03", "N05", "N07", "N18", "N19", "N250", "Z490", "Z491", "Z492", "Z940", "Z992"],
        "keywords": ["chronic kidney disease", "ckd", "renal disease", "renal insufficiency", "renal failure", "kidney disease", "nephropathy", "nephrotic syndrome", "end-stage renal", "esrd", "on dialysis", "hemodialysis", "peritoneal dialysis"]
    },
    {
        "name": "Any Malignancy",
        "weight": 2,
        "icd10_prefixes": ["C00", "C01", "C02", "C03", "C04", "C05", "C06", "C07", "C08", "C09", "C10", "C11", "C12", "C13", "C14", "C15", "C16", "C17", "C18", "C19", "C20", "C21", "C22", "C23", "C24", "C25", "C26", "C30", "C31", "C32", "C33", "C34", "C37", "C38", "C39", "C40", "C41", "C43", "C45", "C46", "C47", "C48", "C49", "C50", "C51", "C52", "C53", "C54", "C55", "C56", "C57", "C58", "C60", "C61", "C62", "C63", "C64", "C65", "C66", "C67", "C68", "C69", "C70", "C71", "C72", "C73", "C74", "C75", "C76", "C81", "C82", "C83", "C84", "C85", "C88", "C90", "C91", "C92", "C93", "C94", "C95", "C96", "C97"],
        "keywords": ["malignancy", "cancer", "carcinoma", "adenocarcinoma", "lymphoma", "leukemia", "melanoma", "sarcoma", "tumor", "neoplasm malignant", "malignant neoplasm"]
    },
    {
        "name": "Moderate or Severe Liver Disease",
        "weight": 3,
        "icd10_prefixes": ["K704", "K711", "K721", "K729", "K765", "K766", "K767"],
        "keywords": ["severe liver", "liver failure", "hepatic failure", "ascites", "variceal bleeding", "portal hypertension", "hepatic encephalopathy"]
    },
    {
        "name": "Metastatic Solid Tumor",
        "weight": 6,
        "icd10_prefixes": ["C77", "C78", "C79", "C80"],
        "keywords": ["secondary malignant neoplasm", "metastatic carcinoma", "metastatic adenocarcinoma", "metastatic melanoma", "metastatic sarcoma", "carcinoma with metastasis", "carcinoma with metastases", "widespread metastases from carcinoma"],
        "exclude_keywords": ["lymphoma", "leukemia", "myeloma", "lymphoid", "hematologic", "haematologic", "haematological", "hematological"]
    },
    {
        "name": "AIDS/HIV",
        "weight": 6,
        "icd10_prefixes": ["B20", "B21", "B22", "B24"],
        "keywords": ["aids", "hiv", "human immunodeficiency virus"]
    }
]


def check_icd10_match(diagnosis_code, prefixes):
    """Check if a diagnosis code matches any of the given ICD-10 prefixes."""
    if not diagnosis_code:
        return False
    code = diagnosis_code.replace(".", "").upper()
    for prefix in prefixes:
        p = prefix.replace(".", "").upper()
        if code.startswith(p):
            return True
    return False


def check_keyword_match(diagnosis_name, keywords):
    """Check if a diagnosis name matches any of the given keywords using word boundaries."""
    if not diagnosis_name or not keywords:
        return False
    import re
    name_lower = diagnosis_name.lower()
    for keyword in keywords:
        keyword_lower = keyword.lower()
        # Use word boundary matching to avoid false positives
        # e.g., "tia" should not match "essential" (substring)
        pattern = r'\b' + re.escape(keyword_lower) + r'\b'
        if re.search(pattern, name_lower):
            return True
    return False


def calculate_age_score(age):
    """Calculate the age-adjusted score for CCI."""
    if age is None:
        return 0
    if age < 50:
        return 0
    elif age < 60:
        return 1
    elif age < 70:
        return 2
    elif age < 80:
        return 3
    else:
        return 4


def calculate_ten_year_mortality(total_score):
    """Calculate estimated 10-year mortality probability."""
    return 1 - 0.983 ** (math.exp(0.9 * total_score))


async def main():
    parser = argparse.ArgumentParser(description="Calculate Charlson Comorbidity Index")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            AND (is_valid IS NULL OR is_valid = true)
            ORDER BY diagnosis_time DESC;
            """
        }
    )

    # Parse diagnoses
    if isinstance(diag_result, str):
        diag_data = json.loads(diag_result)
    else:
        diag_data = diag_result

    diagnoses = []
    if isinstance(diag_data, list) and len(diag_data) > 0:
        rows = diag_data
        if isinstance(diag_data[0], dict) and "result" in diag_data[0]:
            inner = diag_data[0]["result"]
            rows = json.loads(inner) if isinstance(inner, str) else inner
        for row in rows:
            diagnoses.append({
                "diagnosis_name": row.get("diagnosis_name", ""),
                "diagnosis_code": row.get("diagnosis_code", "")
            })

    # Query patient age
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT vi.patient_age, vi.patient_age_unit, pi.birth_date
            FROM patient_information pi
            LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            AND (pi.is_valid IS NULL OR pi.is_valid = true)
            ORDER BY vi.admission_time DESC
            LIMIT 1;
            """
        }
    )

    if isinstance(age_result, str):
        age_data = json.loads(age_result)
    else:
        age_data = age_result

    age = None
    if isinstance(age_data, list) and len(age_data) > 0:
        rows = age_data
        if isinstance(age_data[0], dict) and "result" in age_data[0]:
            inner = age_data[0]["result"]
            rows = json.loads(inner) if isinstance(inner, str) else inner
        if rows:
            age_val = rows[0].get("patient_age")
            age_unit = rows[0].get("patient_age_unit", "")
            if age_val is not None and "year" in str(age_unit).lower():
                age = int(age_val)
            elif rows[0].get("birth_date"):
                from datetime import datetime
                birth = datetime.strptime(str(rows[0]["birth_date"]), "%Y-%m-%d")
                age = (datetime.now() - birth).days // 365

    # Calculate CCI
    matched_comorbidities = []
    comorbidity_score = 0

    # Sort by weight descending so we match higher-weight conditions first
    sorted_comorbidities = sorted(CCI_COMORBIDITIES, key=lambda x: x["weight"], reverse=True)

    # Define mutual exclusivity groups: if a higher-weight condition in a group is matched,
    # don't also count lower-weight conditions in the same group for the same diagnosis
    exclusivity_groups = {
        "malignancy": ["Metastatic Solid Tumor", "Any Malignancy"],  # Only count highest matched
        "diabetes": ["Diabetes with Chronic Complications", "Diabetes without Complications"],
        "liver": ["Moderate or Severe Liver Disease", "Mild Liver Disease"],
    }

    # Build reverse map: category name -> group name
    category_to_group = {}
    for group_name, categories in exclusivity_groups.items():
        for cat in categories:
            category_to_group[cat] = group_name

    matched_categories = set()  # Track which CCI categories have been matched

    for comorbidity in sorted_comorbidities:
        name = comorbidity["name"]
        weight = comorbidity["weight"]
        prefixes = comorbidity["icd10_prefixes"]
        keywords = comorbidity.get("keywords", [])
        exclude_kw = comorbidity.get("exclude_keywords", [])

        # Check if this category is already superseded by a higher-weight match in same group
        group_name = category_to_group.get(name)
        if group_name:
            group_categories = exclusivity_groups[group_name]
            # Find the rank of this category in its group (first = highest weight)
            try:
                rank = group_categories.index(name)
            except ValueError:
                rank = 999
            # If any higher-ranked (higher-weight) category in the same group is already matched, skip
            for higher_cat in group_categories[:rank]:
                if higher_cat in matched_categories:
                    # Skip this category entirely - already covered by higher-weight match
                    name = None
                    break
        if name is None:
            continue

        for diag in diagnoses:
            code = diag["diagnosis_code"]
            diag_name = diag["diagnosis_name"]

            # Check exclusion keywords first
            if check_keyword_match(diag_name, exclude_kw):
                continue

            matched = check_icd10_match(code, prefixes) or check_keyword_match(diag_name, keywords)
            if matched:
                matched_comorbidities.append({
                    "diagnosis_name": diag["diagnosis_name"],
                    "diagnosis_code": code,
                    "cci_category": name,
                    "weight": weight
                })
                comorbidity_score += weight
                matched_categories.add(name)
                break  # Only count each comorbidity once

    # Calculate age score
    age_score = calculate_age_score(age)

    # Calculate total score
    total_score = comorbidity_score + age_score

    # Calculate 10-year mortality
    ten_year_mortality = calculate_ten_year_mortality(total_score)

    # Output results
    result = {
        "patient_id": patient_id,
        "age": age,
        "diagnoses_found": diagnoses,
        "matched_comorbidities": matched_comorbidities,
        "comorbidity_score": comorbidity_score,
        "age_score": age_score,
        "total_score": total_score,
        "ten_year_mortality": round(ten_year_mortality * 100, 1)
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())