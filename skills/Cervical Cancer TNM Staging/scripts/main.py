#!/usr/bin/env python3
"""
Cervical Cancer TNM Staging Calculator
AJCC 8th Edition (2017)

Determines the TNM stage for cervical cancer based on:
- Primary tumor extent (T) from pathology and imaging
- Regional lymph node involvement (N) from imaging and pathology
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

    # Query diagnoses related to cervical cancer
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_source, diagnosis_class_name, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            AND (LOWER(diagnosis_name) LIKE '%cervical%' 
                 OR LOWER(diagnosis_name) LIKE '%cervix%'
                 OR LOWER(diagnosis_name) LIKE '%microinvasive%')
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query examination reports for cervical/colposcopy findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_site, exam_findings, exam_conclusion, intact_exam_report,
                   clinic_diag_name, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (LOWER(exam_site) LIKE '%cervix%'
                 OR LOWER(exam_type) LIKE '%colposcopy%'
                 OR LOWER(exam_conclusion) LIKE '%cervical%'
                 OR LOWER(exam_findings) LIKE '%cervical%')
            ORDER BY report_time DESC
            """
        }
    )

    # Query for imaging evidence of lymph node or distant metastasis
    meta_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_site, exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (LOWER(exam_findings) LIKE '%lymph%'
                 OR LOWER(exam_findings) LIKE '%metasta%'
                 OR LOWER(exam_conclusion) LIKE '%lymph%'
                 OR LOWER(exam_conclusion) LIKE '%metasta%'
                 OR LOWER(exam_findings) LIKE '%nodal%'
                 OR LOWER(exam_conclusion) LIKE '%nodal%')
            ORDER BY report_time DESC
            """
        }
    )

    await manager.cleanup()

    return {
        "diagnoses": diag_result,
        "exams": exam_result,
        "metastasis_imaging": meta_result
    }


def determine_t_stage(diagnoses: list, exams: list) -> tuple:
    """
    Determine T stage based on pathology and imaging findings.
    Returns (T_stage, T_description).
    """
    # First check if TNM is explicitly documented in diagnosis
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower() if isinstance(dx, dict) else str(dx).lower()
        # Check for explicit T stage in diagnosis name
        t_match = re.search(r't(1a1|1a2|1b1|1b2|2a1|2a2|2b|3a|3b|4|is)', dx_name, re.IGNORECASE)
        if t_match:
            t_stage = "T" + t_match.group(1)
            t_stages = {
                "Tis": "Carcinoma in situ (preinvasive)",
                "T1a1": "Stromal invasion ≤3 mm in depth and ≤7 mm in horizontal spread",
                "T1a2": "Stromal invasion >3 mm but ≤5 mm in depth and ≤7 mm in horizontal spread",
                "T1b1": "Clinically visible lesion ≤4 cm in greatest dimension",
                "T1b2": "Clinically visible lesion >4 cm in greatest dimension",
                "T2a1": "Tumor extends beyond uterus, ≤4 cm, without parametrial invasion",
                "T2a2": "Tumor extends beyond uterus, >4 cm, without parametrial invasion",
                "T2b": "Tumor with parametrial invasion",
                "T3a": "Tumor involves lower third of vagina, no extension to pelvic wall",
                "T3b": "Tumor extends to pelvic wall and/or causes hydronephrosis",
                "T4": "Tumor invades bladder/rectum mucosa or extends beyond true pelvis"
            }
            return t_stage, t_stages.get(t_stage, "")

    # Check exam conclusions for T stage clues
    for exam in exams:
        conclusion = exam.get("exam_conclusion", "").lower() if isinstance(exam, dict) else ""
        findings = exam.get("exam_findings", "").lower() if isinstance(exam, dict) else ""
        combined = conclusion + " " + findings

        # Check for microinvasive keywords
        if "microinvasive" in combined:
            if re.search(r'\u2264\s*3\s*mm|depth[^.]*\u2264[^.]*3\s*mm|stromal invasion[^.]*\u2264[^.]*3\s*mm', combined):
                return "T1a1", "Stromal invasion ≤3 mm in depth and ≤7 mm in horizontal spread"
            if re.search(r'>\s*3\s*mm|depth[^.]*3[^.]*5\s*mm|>3.*\u22645\s*mm', combined):
                return "T1a2", "Stromal invasion >3 mm but ≤5 mm in depth and ≤7 mm in horizontal spread"
            # Default microinvasive to T1a1 if no depth specified
            return "T1a1", "Microinvasive carcinoma (assumed ≤3 mm depth per documentation)"

        # Check for confined to cervix
        if "confined to cervix" in combined or "confined to the cervix" in combined:
            if "visible" in combined or "clinically visible" in combined:
                size_match = re.search(r'(\d+(\.\d+)?)\s*cm', combined)
                if size_match:
                    size = float(size_match.group(1))
                    if size <= 4:
                        return "T1b1", f"Clinically visible lesion ≤4 cm ({size} cm)"
                    else:
                        return "T1b2", f"Clinically visible lesion >4 cm ({size} cm)"
                return "T1b", "Clinically visible lesion confined to cervix (size not specified)"
            return "T1a", "Microscopically invasive carcinoma confined to cervix"

        # Check for parametrial invasion
        if "parametrial" in combined:
            return "T2b", "Tumor with parametrial invasion"

        # Check for pelvic wall
        if "pelvic wall" in combined:
            if "lower third" in combined and "vagina" in combined:
                return "T3a", "Tumor involves lower third of vagina"
            return "T3b", "Tumor extends to pelvic wall"

        # Check for bladder/rectum invasion
        if "bladder" in combined or "rectum" in combined:
            return "T4", "Tumor invades bladder or rectum mucosa"

    return "TX", "Primary tumor cannot be assessed from available data"


def determine_n_stage(diagnoses: list, exams: list, meta_imaging: list) -> tuple:
    """
    Determine N stage based on lymph node assessment.
    Returns (N_stage, N_description).
    """
    # Check diagnosis for explicit N stage
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower() if isinstance(dx, dict) else str(dx).lower()
        n_match = re.search(r'\bn([01x])\b', dx_name, re.IGNORECASE)
        if n_match:
            n_val = n_match.group(1).upper()
            n_descriptions = {
                "0": "No regional lymph node metastasis",
                "1": "Regional lymph node metastasis present",
                "X": "Regional lymph nodes cannot be assessed"
            }
            return "N" + n_val, n_descriptions.get(n_val, "")

    # Check exams for nodal status
    all_reports = []
    for exam in exams:
        combined = ""
        if isinstance(exam, dict):
            combined = (exam.get("exam_conclusion", "") + " " + exam.get("exam_findings", "")).lower()
        all_reports.append(combined)
    for img in meta_imaging:
        combined = ""
        if isinstance(img, dict):
            combined = (img.get("exam_conclusion", "") + " " + img.get("exam_findings", "")).lower()
        all_reports.append(combined)

    for text in all_reports:
        if "nodal" in text or "lymph node" in text or "nodal metastasis" in text:
            if "no " in text and ("nodal" in text or "lymph" in text):
                return "N0", "No regional lymph node metastasis on imaging/clinical assessment"
            if "metasta" in text and ("nodal" in text or "lymph" in text):
                return "N1", "Regional lymph node metastasis present"
            if "enlarged" in text and ("lymph" in text or "nodal" in text):
                return "N1", "Enlarged lymph nodes suspicious for metastasis"
            if "negative" in text and ("lymph" in text or "nodal" in text):
                return "N0", "Lymph nodes negative for metastasis"

        # Check for N0 explicitly stated
        if "n0" in text:
            return "N0", "No regional lymph node metastasis"
        if "n1" in text:
            return "N1", "Regional lymph node metastasis present"

    return "NX", "Regional lymph nodes cannot be assessed from available data"


def determine_m_stage(diagnoses: list, exams: list, meta_imaging: list) -> tuple:
    """
    Determine M stage based on distant metastasis assessment.
    Returns (M_stage, M_description).
    """
    # Check diagnosis for explicit M stage
    for dx in diagnoses:
        dx_name = dx.get("diagnosis_name", "").lower() if isinstance(dx, dict) else str(dx).lower()
        m_match = re.search(r'\bm([01x])\b', dx_name, re.IGNORECASE)
        if m_match:
            m_val = m_match.group(1).upper()
            m_descriptions = {
                "0": "No distant metastasis",
                "1": "Distant metastasis present",
                "X": "Distant metastasis cannot be assessed"
            }
            return "M" + m_val, m_descriptions.get(m_val, "")

    # Check exams for metastasis
    all_reports = []
    for exam in exams:
        combined = ""
        if isinstance(exam, dict):
            combined = (exam.get("exam_conclusion", "") + " " + exam.get("exam_findings", "")).lower()
        all_reports.append(combined)
    for img in meta_imaging:
        combined = ""
        if isinstance(img, dict):
            combined = (img.get("exam_conclusion", "") + " " + img.get("exam_findings", "")).lower()
        all_reports.append(combined)

    for text in all_reports:
        if "distant metasta" in text or "metastatic deposit" in text:
            return "M1", "Distant metastasis present"
        if "no " in text and "metasta" in text:
            return "M0", "No distant metastasis on imaging/clinical assessment"
        if "m0" in text:
            return "M0", "No distant metastasis"
        if "m1" in text:
            return "M1", "Distant metastasis present"

    return "MX", "Distant metastasis cannot be assessed from available data"


def get_figo_stage(t_stage: str, n_stage: str, m_stage: str) -> str:
    """Map TNM to FIGO stage."""
    if m_stage == "M1":
        return "IVB"
    if t_stage == "T4":
        return "IVA"
    if n_stage == "N1":
        # Note: FIGO 2018 differentiates pelvic vs para-aortic
        return "IIIC"  # Sub-classification requires nodal location
    if t_stage in ["T3b"]:
        return "IIIB"
    if t_stage in ["T3a"]:
        return "IIIA"
    if t_stage in ["T2b"]:
        return "IIB"
    if t_stage in ["T2a2"]:
        return "IIA2"
    if t_stage in ["T2a1"]:
        return "IIA1"
    if t_stage in ["T2a"]:
        return "IIA"
    if t_stage in ["T1b2"]:
        return "IB2"
    if t_stage in ["T1b1"]:
        return "IB1"
    if t_stage in ["T1b"]:
        return "IB"
    if t_stage in ["T1a2"]:
        return "IA2"
    if t_stage in ["T1a1"]:
        return "IA1"
    if t_stage in ["T1a"]:
        return "IA"
    if t_stage in ["T1"]:
        return "I"
    if t_stage == "Tis":
        return "0"
    return "Unknown"


def get_ajcc_stage_group(t_stage: str, n_stage: str, m_stage: str) -> str:
    """Determine AJCC prognostic stage group."""
    if m_stage == "M1":
        return "IVB"
    if t_stage == "T4":
        return "IVA"
    if n_stage == "N1":
        return "IIIC"
    # N0, M0
    stage_map = {
        "T1a1": "IA1", "T1a2": "IA2",
        "T1b1": "IB1", "T1b2": "IB2",
        "T2a1": "IIA1", "T2a2": "IIA2",
        "T2b": "IIB",
        "T3a": "IIIA", "T3b": "IIIB",
    }
    return stage_map.get(t_stage, "Unknown")


def parse_sql_result(raw) -> list:
    """Parse SQL result from MCP manager into a list of record dicts."""
    if isinstance(raw, list):
        # Could already be a list of records
        if len(raw) > 0 and isinstance(raw[0], dict):
            # Check if it's the [{"sql_id": ..., "result": [...]}] format
            if "result" in raw[0]:
                rows = raw[0]["result"]
                if isinstance(rows, list) and len(rows) > 0:
                    # Each row might be a dict with a single key (the SQL expression)
                    first_row = rows[0]
                    if isinstance(first_row, dict):
                        # If there's a single JSON key, unwrap it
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
                # Already a list of record dicts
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


async def main(patient_id: str):
    """Main function to compute Cervical Cancer TNM Staging."""
    # Query patient data from EHR
    data = await query_patient_data(patient_id)

    # Parse results
    diag_raw = data.get("diagnoses", {})
    exam_raw = data.get("exams", {})
    meta_raw = data.get("metastasis_imaging", {})

    # Extract list of records from SQL results
    diagnoses = parse_sql_result(diag_raw)
    exams = parse_sql_result(exam_raw)
    meta_imaging = parse_sql_result(meta_raw)

    # Determine TNM stages
    t_stage, t_description = determine_t_stage(diagnoses, exams)
    n_stage, n_description = determine_n_stage(diagnoses, exams, meta_imaging)
    m_stage, m_description = determine_m_stage(diagnoses, exams, meta_imaging)

    # Determine FIGO and AJCC stage groups
    figo_stage = get_figo_stage(t_stage, n_stage, m_stage)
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
        "FIGO_stage": figo_stage,
        "AJCC_stage_group": ajcc_stage,
        "TNM_combined": f"{t_stage} {n_stage} {m_stage}",
        "staging_system": "AJCC 8th Edition (2017)"
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cervical Cancer TNM Staging Calculator (AJCC 2017)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID to query EHR data")
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
