#!/usr/bin/env python3
"""
Lung Cancer TNM Staging Calculator
AJCC 8th Edition (2017)

Determines the TNM stage for lung cancer based on:
- Primary tumor size and extent (T) from imaging and pathology
- Regional lymph node involvement (N) from imaging, EBUS, and pathology
- Distant metastasis (M) from imaging and clinical assessment
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient diagnosis, examination, and lab data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnoses related to lung cancer
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_source, diagnosis_class_name, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            AND (LOWER(diagnosis_name) LIKE '%lung%'
                 OR LOWER(diagnosis_name) LIKE '%pulmonary%'
                 OR LOWER(diagnosis_name) LIKE '%nodule%'
                 OR LOWER(diagnosis_name) LIKE '%bronch%')
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query examination reports for chest/lung imaging findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_site, exam_item_name, exam_findings, exam_conclusion, intact_exam_report,
                   clinic_diag_name, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (LOWER(exam_site) LIKE '%chest%'
                 OR LOWER(exam_site) LIKE '%lung%'
                 OR LOWER(exam_item_name) LIKE '%chest%'
                 OR LOWER(exam_item_name) LIKE '%lung%'
                 OR LOWER(exam_item_name) LIKE '%pet%'
                 OR LOWER(exam_item_name) LIKE '%ebus%'
                 OR LOWER(exam_item_name) LIKE '%bronch%'
                 OR LOWER(exam_findings) LIKE '%lung%'
                 OR LOWER(exam_findings) LIKE '%pulmonary%'
                 OR LOWER(exam_findings) LIKE '%nodule%'
                 OR LOWER(exam_conclusion) LIKE '%lung%'
                 OR LOWER(exam_conclusion) LIKE '%pulmonary%'
                 OR LOWER(exam_conclusion) LIKE '%nodule%')
            ORDER BY report_time DESC
            """
        }
    )

    # Query admission record for clinical context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   accessory_examination, discharge_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    return {
        "diagnoses": diag_result,
        "exams": exam_result,
        "admission": admit_result
    }


def parse_sql_result(raw) -> list:
    """Parse SQL result from MCP manager into a list of record dicts."""
    if isinstance(raw, list):
        if len(raw) > 0 and isinstance(raw[0], dict):
            if "result" in raw[0]:
                rows = raw[0]["result"]
                if isinstance(rows, list) and len(rows) > 0:
                    first_row = rows[0]
                    if isinstance(first_row, dict):
                        values = list(first_row.values())
                        if len(values) == 1:
                            val = values[0]
                            if isinstance(val, list):
                                return val
                            elif isinstance(val, dict):
                                return [val]
                        return rows
                    return rows
                return []
            else:
                return raw
        return []
    elif isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parse_sql_result(parsed)
        except (json.JSONDecodeError, TypeError):
            return []
    elif isinstance(raw, dict):
        if "result" in raw:
            return parse_sql_result([raw])
        return [raw]
    return []


def extract_tumor_size(text: str) -> float:
    """Extract tumor size in cm from clinical text."""
    # Look for patterns like "1.9 cm", "2.0 cm", "3.1 cm"
    size_match = re.search(r'(\d+\.?\d*)\s*cm', text)
    if size_match:
        return float(size_match.group(1))
    # Look for mm sizes
    size_match_mm = re.search(r'(\d+\.?\d*)\s*mm', text)
    if size_match_mm:
        return float(size_match_mm.group(1)) / 10.0
    return None


def determine_t_stage(diagnoses: list, exams: list, admission: list) -> tuple:
    """
    Determine T stage based on imaging, pathology, and clinical findings.
    Returns (T_stage, T_description).
    """
    # Collect all text for analysis
    all_text = ""
    for dx in diagnoses:
        if isinstance(dx, dict):
            all_text += " " + dx.get("diagnosis_name", "")
    for exam in exams:
        if isinstance(exam, dict):
            all_text += " " + exam.get("exam_findings", "")
            all_text += " " + exam.get("exam_conclusion", "")
    for adm in admission:
        if isinstance(adm, dict):
            all_text += " " + adm.get("accessory_examination", "")
            all_text += " " + adm.get("discharge_diagnosis", "")

    all_text_lower = all_text.lower()

    # Check for explicit T stage in diagnosis
    for dx in diagnoses:
        if isinstance(dx, dict):
            dx_name = dx.get("diagnosis_name", "").lower()
            t_match = re.search(r'\bt(1a|1b|1c|2a|2b|3|4|is)\b', dx_name, re.IGNORECASE)
            if t_match:
                t_val = t_match.group(1)
                t_stage = "T" + t_val
                t_descriptions = {
                    "Tis": "Carcinoma in situ",
                    "T1a": "Tumor ≤1 cm in greatest dimension",
                    "T1b": "Tumor >1 cm but ≤2 cm in greatest dimension",
                    "T1c": "Tumor >2 cm but ≤3 cm in greatest dimension",
                    "T2a": "Tumor >3 cm but ≤4 cm, or tumor with visceral pleura involvement/main bronchus involvement/atelectasis",
                    "T2b": "Tumor >4 cm but ≤5 cm",
                    "T3": "Tumor >5 cm but ≤7 cm, or invasion of chest wall/phrenic nerve/parietal pericardium, or same lobe separate nodule(s)",
                    "T4": "Tumor >7 cm, or invasion of mediastinum/heart/great vessels/trachea/esophagus/vertebral body/carina, or different ipsilateral lobe nodule(s)"
                }
                return t_stage, t_descriptions.get(t_stage, "")

    # Check for carcinoma in situ
    if "carcinoma in situ" in all_text_lower or "adenocarcinoma in situ" in all_text_lower:
        # Only if specifically referring to lung
        if re.search(r'lung.*in situ|in situ.*lung|pulmonary.*in situ|in situ.*pulmonary', all_text_lower):
            return "Tis", "Carcinoma in situ of the lung"

    # Extract tumor size and determine T stage
    tumor_size = extract_tumor_size(all_text)

    # Additional T2 features
    has_main_bronchus = bool(re.search(r'main bronchus|involves main bronchus|bronchoscopic.*main', all_text_lower))
    has_visceral_pleura = bool(re.search(r'visceral pleura', all_text_lower))
    has_atelectasis = bool(re.search(r'atelectasis|obstructive pneumonitis', all_text_lower))
    has_endobronchial = bool(re.search(r'endobronchial', all_text_lower))
    no_endobronchial = bool(re.search(r'no endobronchial', all_text_lower))

    # Check for T3/T4 features
    has_chest_wall = bool(re.search(r'chest wall|parietal pleura', all_text_lower))
    has_parietal_pericardium = bool(re.search(r'parietal pericardium', all_text_lower))
    has_phrenic_nerve = bool(re.search(r'phrenic nerve', all_text_lower))
    has_mediastinal_invasion = bool(re.search(r'mediastinal invasion|invades mediastinum|mediastinal invasion', all_text_lower))
    has_great_vessels = bool(re.search(r'great vessel|aorta|svc|superior vena cava', all_text_lower))
    has_vertebral = bool(re.search(r'vertebral|spine', all_text_lower))
    has_trachea = bool(re.search(r'trachea.*invasion|invades trachea', all_text_lower))
    has_esophagus = bool(re.search(r'esophagus.*invasion|invades esophag', all_text_lower))
    same_lobe_nodule = bool(re.search(r'same lobe.*nodule|separate.*same lobe', all_text_lower))
    diff_lobe_nodule = bool(re.search(r'different.*ipsilateral.*lobe|contralateral.*lobe.*nodule', all_text_lower))

    # Determine T stage based on features
    # T4 features
    if has_mediastinal_invasion or has_great_vessels or has_trachea or has_esophagus or has_vertebral:
        return "T4", "Tumor invades mediastinal structures"
    if diff_lobe_nodule:
        return "T4", "Separate tumor nodule(s) in a different ipsilateral lobe"

    # T3 features
    if tumor_size is not None and tumor_size > 5 and tumor_size <= 7:
        if has_chest_wall or has_parietal_pericardium or has_phrenic_nerve or same_lobe_nodule:
            return "T3", f"Tumor >5 cm but ≤7 cm ({tumor_size} cm) with additional T3 features"
        return "T3", f"Tumor >5 cm but ≤7 cm ({tumor_size} cm)"
    if has_chest_wall or has_parietal_pericardium or has_phrenic_nerve or same_lobe_nodule:
        return "T3", "Tumor with chest wall invasion, phrenic nerve, parietal pericardium, or same lobe separate nodule(s)"

    # T2 features
    if tumor_size is not None:
        if tumor_size > 4 and tumor_size <= 5:
            return "T2b", f"Tumor >4 cm but ≤5 cm ({tumor_size} cm)"
        if tumor_size > 3 and tumor_size <= 4:
            if has_main_bronchus or has_visceral_pleura or has_atelectasis:
                return "T2a", f"Tumor >3 cm but ≤4 cm ({tumor_size} cm) with T2 features"
            return "T2a", f"Tumor >3 cm but ≤4 cm ({tumor_size} cm)"
        if has_main_bronchus or has_visceral_pleura or has_atelectasis:
            if tumor_size <= 3:
                return "T2", f"Tumor ≤3 cm ({tumor_size} cm) with T2 features (visceral pleura, main bronchus, or atelectasis)"

        # T1 subcategories
        if tumor_size > 2 and tumor_size <= 3:
            return "T1c", f"Tumor >2 cm but ≤3 cm ({tumor_size} cm)"
        if tumor_size > 1 and tumor_size <= 2:
            return "T1b", f"Tumor >1 cm but ≤2 cm ({tumor_size} cm)"
        if tumor_size <= 1:
            return "T1a", f"Tumor ≤1 cm ({tumor_size} cm)"

    # If T2 features present but size unknown
    if has_main_bronchus or has_visceral_pleura or has_atelectasis:
        return "T2", "Tumor with T2 features (visceral pleura, main bronchus, or atelectasis)"

    return "TX", "Primary tumor cannot be assessed from available data"


def determine_n_stage(diagnoses: list, exams: list, admission: list) -> tuple:
    """
    Determine N stage based on lymph node assessment.
    Returns (N_stage, N_description).
    """
    # Collect all text
    all_text = ""
    for dx in diagnoses:
        if isinstance(dx, dict):
            all_text += " " + dx.get("diagnosis_name", "")
    for exam in exams:
        if isinstance(exam, dict):
            all_text += " " + exam.get("exam_findings", "")
            all_text += " " + exam.get("exam_conclusion", "")
    for adm in admission:
        if isinstance(adm, dict):
            all_text += " " + adm.get("accessory_examination", "")
            all_text += " " + adm.get("discharge_diagnosis", "")

    all_text_lower = all_text.lower()

    # Check for explicit N stage in diagnosis
    for dx in diagnoses:
        if isinstance(dx, dict):
            dx_name = dx.get("diagnosis_name", "").lower()
            n_match = re.search(r'\bn([0123x])\b', dx_name, re.IGNORECASE)
            if n_match:
                n_val = n_match.group(1)
                n_descriptions = {
                    "0": "No regional lymph node metastasis",
                    "1": "Ipsilateral peribronchial/hilar/intrapulmonary lymph node metastasis",
                    "2": "Ipsilateral mediastinal/subcarinal lymph node metastasis",
                    "3": "Contralateral mediastinal/hilar or supraclavicular lymph node metastasis",
                    "X": "Regional lymph nodes cannot be assessed"
                }
                return "N" + n_val, n_descriptions.get(n_val, "")

    # Check for EBUS results
    has_ebus_negative = bool(re.search(r'ebus.*negative|negative.*ebus|rose.*negative|tbna.*negative', all_text_lower))
    has_ebus_stations = bool(re.search(r'station.*4[r]|station.*7|station.*11', all_text_lower) or
                            re.search(r'4r.*7.*11r|stations.*4r', all_text_lower))

    # Check for nodal status keywords
    has_no_lymphadenopathy = bool(re.search(r'no.*(lymphadenopathy|adenopathy|lymph node|nodal)', all_text_lower))
    has_n0 = bool(re.search(r'\bn0\b', all_text_lower))
    has_negative_nodes = bool(re.search(r'negative.*(lymph|node|nodal|malignancy)', all_text_lower))

    # N1 features
    has_hilar_nodes = bool(re.search(r'hilar.*(enlarged|metasta|positive|malignancy)', all_text_lower))
    has_n1 = bool(re.search(r'\bn1\b', all_text_lower))

    # N2 features
    has_mediastinal_nodes = bool(re.search(r'mediastinal.*(enlarged|metasta|positive|malignancy)', all_text_lower))
    has_subcarinal_nodes = bool(re.search(r'subcarinal.*(enlarged|metasta|positive|malignancy)', all_text_lower))
    has_n2 = bool(re.search(r'\bn2\b', all_text_lower))

    # N3 features
    has_contralateral_nodes = bool(re.search(r'contralateral.*(lymph|node|nodal)', all_text_lower))
    has_supraclavicular = bool(re.search(r'supraclavicular.*(metasta|positive|malignancy|enlarged)', all_text_lower))
    has_n3 = bool(re.search(r'\bn3\b', all_text_lower))

    # Determine N stage
    if has_n3 or has_contralateral_nodes or has_supraclavicular:
        return "N3", "Contralateral mediastinal/hilar or supraclavicular lymph node metastasis"

    if has_n2 or has_mediastinal_nodes or has_subcarinal_nodes:
        return "N2", "Ipsilateral mediastinal/subcarinal lymph node metastasis"

    if has_n1 or has_hilar_nodes:
        return "N1", "Ipsilateral peribronchial/hilar/intrapulmonary lymph node metastasis"

    if has_n0:
        return "N0", "No regional lymph node metastasis"

    if has_ebus_negative and has_no_lymphadenopathy:
        return "N0", "No regional lymph node metastasis (confirmed by EBUS-TBNA and imaging)"

    if has_ebus_negative:
        return "N0", "No regional lymph node metastasis (EBUS-TBNA negative)"

    if has_no_lymphadenopathy:
        return "N0", "No regional lymph node metastasis on imaging"

    if has_negative_nodes:
        return "N0", "No regional lymph node metastasis (nodes negative)"

    return "NX", "Regional lymph nodes cannot be assessed from available data"


def determine_m_stage(diagnoses: list, exams: list, admission: list) -> tuple:
    """
    Determine M stage based on distant metastasis assessment.
    Returns (M_stage, M_description).
    """
    # Collect all text
    all_text = ""
    for dx in diagnoses:
        if isinstance(dx, dict):
            all_text += " " + dx.get("diagnosis_name", "")
    for exam in exams:
        if isinstance(exam, dict):
            all_text += " " + exam.get("exam_findings", "")
            all_text += " " + exam.get("exam_conclusion", "")
    for adm in admission:
        if isinstance(adm, dict):
            all_text += " " + adm.get("accessory_examination", "")
            all_text += " " + adm.get("discharge_diagnosis", "")

    all_text_lower = all_text.lower()

    # Check for explicit M stage in diagnosis
    for dx in diagnoses:
        if isinstance(dx, dict):
            dx_name = dx.get("diagnosis_name", "").lower()
            m_match = re.search(r'\bm([01][abc]?)\b', dx_name, re.IGNORECASE)
            if m_match:
                m_val = m_match.group(1)
                if m_val == "0":
                    return "M0", "No distant metastasis"
                elif m_val == "1a":
                    return "M1a", "Contralateral lobe nodule(s), pleural/pericardial nodules, or malignant effusion"
                elif m_val == "1b":
                    return "M1b", "Single extrathoracic metastasis in a single organ"
                elif m_val == "1c":
                    return "M1c", "Multiple extrathoracic metastases in one or more organs"
                elif m_val == "1":
                    return "M1", "Distant metastasis present"

    # Check for M1 features
    has_contralateral_nodule = bool(re.search(r'contralateral.*lobe.*nodule|nodule.*contralateral.*lobe', all_text_lower))
    has_pleural_nodules = bool(re.search(r'pleural.*nodule|malignant.*pleural.*effusion', all_text_lower))
    has_m1a = bool(re.search(r'\bm1a\b', all_text_lower))
    has_m1b = bool(re.search(r'\bm1b\b', all_text_lower))
    has_m1c = bool(re.search(r'\bm1c\b', all_text_lower))

    # Check for distant metastasis
    has_distant_mets = bool(re.search(r'distant metasta|metastatic.*distant|brain metasta|liver metasta|bone metasta|adrenal metasta', all_text_lower))
    has_no_distant = bool(re.search(r'no.*(distant|other).*disease|no other distant|no distant metast|no additional distant', all_text_lower))
    has_m0 = bool(re.search(r'\bm0\b', all_text_lower))

    if has_m1c:
        return "M1c", "Multiple extrathoracic metastases in one or more organs"
    if has_m1b:
        return "M1b", "Single extrathoracic metastasis in a single organ"
    if has_m1a or has_contralateral_nodule or has_pleural_nodules:
        return "M1a", "Contralateral lobe nodule(s), pleural/pericardial nodules, or malignant effusion"

    if has_distant_mets:
        return "M1", "Distant metastasis present"

    if has_m0 or has_no_distant:
        return "M0", "No distant metastasis"

    return "MX", "Distant metastasis cannot be assessed from available data"


def get_ajcc_stage_group(t_stage: str, n_stage: str, m_stage: str) -> str:
    """Determine AJCC prognostic stage group (8th edition)."""
    # M1 stages
    if m_stage == "M1c":
        return "IVB"
    if m_stage in ["M1a", "M1b"]:
        return "IVA"
    if m_stage == "M1":
        return "IV"

    # M0 staging
    if m_stage == "M0":
        # N3
        if n_stage == "N3":
            if t_stage in ["T3", "T4"]:
                return "IIIC"
            return "IIIB"

        # N2
        if n_stage == "N2":
            if t_stage in ["T3", "T4"]:
                return "IIIB"
            return "IIIA"

        # N1
        if n_stage == "N1":
            if t_stage in ["T4"]:
                return "IIIA"
            if t_stage in ["T3"]:
                return "IIIA"
            return "IIB"

        # N0
        if n_stage == "N0":
            if t_stage == "T4":
                return "IIIA"
            if t_stage == "T3":
                return "IIB"
            if t_stage == "T2b":
                return "IIA"
            if t_stage == "T2a":
                return "IB"
            if t_stage == "T1c":
                return "IA3"
            if t_stage == "T1b":
                return "IA2"
            if t_stage == "T1a":
                return "IA1"
            if t_stage == "Tis":
                return "0"
            if t_stage == "T1":
                return "IA"
            if t_stage == "T2":
                return "IB"

    return "Unknown"


async def main(patient_id: str):
    """Main function to compute Lung Cancer TNM Staging."""
    # Query patient data from EHR
    data = await query_patient_data(patient_id)

    # Parse results
    diag_raw = data.get("diagnoses", {})
    exam_raw = data.get("exams", {})
    admit_raw = data.get("admission", {})

    # Extract list of records from SQL results
    diagnoses = parse_sql_result(diag_raw)
    exams = parse_sql_result(exam_raw)
    admission = parse_sql_result(admit_raw)

    # Determine TNM stages
    t_stage, t_description = determine_t_stage(diagnoses, exams, admission)
    n_stage, n_description = determine_n_stage(diagnoses, exams, admission)
    m_stage, m_description = determine_m_stage(diagnoses, exams, admission)

    # Determine AJCC stage group
    ajcc_stage = get_ajcc_stage_group(t_stage, n_stage, m_stage)

    # Output results
    result = {
        "patient_id": patient_id,
        "T_stage": t_stage,
        "T_description": t_description,
        "N_stage": n_stage,
        "N_description": n_description,
        "M_stage": m_stage,
        "M_description": m_description,
        "AJCC_stage_group": ajcc_stage,
        "TNM_combined": f"{t_stage} {n_stage} {m_stage}",
        "staging_system": "AJCC 8th Edition (2017)"
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lung Cancer TNM Staging Calculator (AJCC 8th Edition)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID to query EHR data")
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
