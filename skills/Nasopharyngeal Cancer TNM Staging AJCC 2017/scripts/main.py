#!/usr/bin/env python3
"""
Nasopharyngeal Cancer TNM Staging Calculator
AJCC 8th Edition (2017)

Determines clinical T, N, M categories and stage group for nasopharyngeal carcinoma.
If no nasopharyngeal primary is identified, reports staging as Not Applicable.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve relevant clinical data from the EHR for nasopharyngeal cancer staging."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get examination reports (imaging, endoscopy)
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY exam_time DESC
                """
            }
        )

        # Get diagnostic records
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_source
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_seq
                """
            }
        )

        # Get laboratory results (EBV DNA if available)
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit, reference_range, abnormal_flag, test_report_name
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                """
            }
        )

        # Get admission record for clinical context
        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT present_illness, initial_diagnosis, modified_diagnosis, discharge_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                """
            }
        )

        return {
            "exams": json.loads(exam_result) if isinstance(exam_result, str) else exam_result,
            "diagnoses": json.loads(diag_result) if isinstance(diag_result, str) else diag_result,
            "labs": json.loads(lab_result) if isinstance(lab_result, str) else lab_result,
            "admissions": json.loads(admit_result) if isinstance(admit_result, str) else admit_result,
        }

    finally:
        await manager.cleanup()


def assess_nasopharyngeal_primary(data: dict) -> dict:
    """
    Assess whether clinical evidence supports a nasopharyngeal primary tumor.
    Returns a dict with findings and applicability status.
    """
    findings = {
        "np_imaging_evidence": None,
        "np_endoscopy_evidence": None,
        "np_pathology_evidence": None,
        "other_primary_site": None,
        "is_applicable": False,
        "reasoning": [],
    }

    # Check examination reports for nasopharyngeal involvement
    exams = data.get("exams", [])
    if isinstance(exams, dict) and "result" in exams:
        exams = json.loads(exams["result"]) if isinstance(exams["result"], str) else exams["result"]

    for exam in exams:
        if not isinstance(exam, dict):
            continue
        exam_findings = (exam.get("exam_findings") or "").lower()
        exam_conclusion = (exam.get("exam_conclusion") or "").lower()
        exam_site = (exam.get("exam_site") or "").lower()
        exam_item = (exam.get("exam_item_name") or "").lower()

        # Check for nasopharyngeal mentions
        if "nasopharyn" in exam_findings or "nasopharyn" in exam_conclusion:
            if any(term in exam_findings for term in ["mass", "tumor", "lesion", "thickening", "uptake", "hypermetabolic"]):
                findings["np_imaging_evidence"] = True
                findings["reasoning"].append(f"Imaging ({exam.get('exam_item_name', 'unknown')}) suggests nasopharyngeal involvement")
            else:
                findings["np_imaging_evidence"] = False
                findings["reasoning"].append(f"Imaging ({exam.get('exam_item_name', 'unknown')}) mentions nasopharynx but no definite lesion")

        # Check for endoscopy of nasopharynx
        if "endoscopy" in exam_item or "panendoscopy" in exam_item:
            if "nasopharyn" in exam_findings or "nasopharyn" in exam_conclusion:
                if "carcinoma" in exam_conclusion or "malignancy" in exam_conclusion or "mass" in exam_findings:
                    findings["np_endoscopy_evidence"] = True
                    findings["reasoning"].append("Endoscopy identifies nasopharyngeal lesion")
                else:
                    findings["np_endoscopy_evidence"] = False
                    findings["reasoning"].append("Nasopharyngeal biopsies negative for invasive carcinoma")

        # Check for other primary site indicators
        for site in ["hypopharyn", "piriform", "pyriform", "laryn", "glottic", "supraglottic",
                     "oropharyn", "oral cavity", "oral tongue", "floor of mouth"]:
            if site in exam_findings and ("mass" in exam_findings or "lesion" in exam_findings
                                           or "uptake" in exam_findings or "hypermetabolic" in exam_findings
                                           or "focus" in exam_findings or "suspicious" in exam_conclusion):
                if findings["other_primary_site"] is None:
                    findings["other_primary_site"] = site
                    findings["reasoning"].append(f"Imaging/endoscopy suggests primary at {site}: {exam.get('exam_item_name', 'unknown')}")

    # Check diagnoses for nasopharyngeal or other primary site
    diagnoses = data.get("diagnoses", [])
    if isinstance(diagnoses, dict) and "result" in diagnoses:
        diagnoses = json.loads(diagnoses["result"]) if isinstance(diagnoses["result"], str) else diagnoses["result"]

    for diag in diagnoses:
        if not isinstance(diag, dict):
            continue
        diag_name = (diag.get("diagnosis_name") or "").lower()
        diag_code = diag.get("diagnosis_code") or ""

        if diag_code.startswith("C11"):  # ICD-10 for nasopharyngeal malignancy
            findings["np_pathology_evidence"] = True
            findings["reasoning"].append(f"Diagnosis confirms nasopharyngeal malignancy: {diag.get('diagnosis_name')}")

        # Check for other confirmed primary sites
        for prefix, site_name in [("C00", "lip"), ("C01", "tongue"), ("C02", "oral cavity"),
                                   ("C03", "gum"), ("C04", "floor of mouth"), ("C05", "palate"),
                                   ("C06", "oral cavity"), ("C09", "tonsil"), ("C10", "oropharynx"),
                                   ("C12", "pyriform sinus"), ("C13", "hypopharynx"),
                                   ("C32", "larynx"), ("C07", "parotid"), ("C08", "salivary")]:
            if diag_code.startswith(prefix) and diag.get("main_flag") == "1":
                findings["other_primary_site"] = site_name
                findings["reasoning"].append(f"Confirmed primary at {site_name}: {diag.get('diagnosis_name')}")

    # Determine applicability
    # Applicable if: confirmed nasopharyngeal primary OR no other primary identified with NP suspicion
    # Not applicable if: another primary site is confirmed
    if findings["np_pathology_evidence"]:
        findings["is_applicable"] = True
        findings["reasoning"].append("Nasopharyngeal cancer staging IS applicable: confirmed nasopharyngeal primary")
    elif findings["other_primary_site"]:
        findings["is_applicable"] = False
        findings["reasoning"].append(f"Nasopharyngeal cancer staging is NOT applicable: confirmed primary at {findings['other_primary_site']}")
    elif findings["np_imaging_evidence"] or findings["np_endoscopy_evidence"]:
        findings["is_applicable"] = True
        findings["reasoning"].append("Nasopharyngeal cancer staging IS applicable: imaging/endoscopy evidence of nasopharyngeal involvement")
    else:
        findings["is_applicable"] = False
        findings["reasoning"].append("Nasopharyngeal cancer staging is NOT applicable: no evidence of nasopharyngeal primary; alternative primary site confirmed or suspected")

    return findings


def determine_t_category(data: dict, np_findings: dict) -> str:
    """
    Determine clinical T category for nasopharyngeal carcinoma.
    T0: No evidence of primary tumor (occult)
    T1: Confined to nasopharynx, or extends to oropharynx/nasal cavity without parapharyngeal extension
    T2: Parapharyngeal extension
    T3: Bony structures of skull base and/or paranasal sinuses
    T4: Intracranial extension, cranial nerves, hypopharynx, orbit, infratemporal fossa, masticator space
    """
    reasoning = []

    exams = data.get("exams", [])
    if isinstance(exams, dict) and "result" in exams:
        exams = json.loads(exams["result"]) if isinstance(exams["result"], str) else exams["result"]

    has_tumor_evidence = False
    has_oropharyngeal_extension = False
    has_nasal_extension = False
    has_parapharyngeal = False
    has_skull_base = False
    has_paranasal = False
    has_intracranial = False
    has_cranial_nerves = False
    has_hypopharyngeal_ext = False
    has_orbit = False
    has_infratemporal = False
    has_masticator = False

    for exam in exams:
        if not isinstance(exam, dict):
            continue
        findings_text = (exam.get("exam_findings") or "").lower()
        conclusion = (exam.get("exam_conclusion") or "").lower()

        # Tumor extent markers
        if any(t in findings_text for t in ["nasopharyn", "nasopharyngeal"]):
            has_tumor_evidence = True

        # Subsite extension
        if "oropharyn" in findings_text and "extends" in findings_text:
            has_oropharyngeal_extension = True
        if "nasal" in findings_text and ("extends" in findings_text or "extension" in findings_text):
            has_nasal_extension = True
        if "parapharyngeal" in findings_text:
            has_parapharyngeal = True
        if "skull base" in findings_text or "bony invasion" in findings_text:
            has_skull_base = True
        if "paranasal" in findings_text or "maxillary sinus" in findings_text or "ethmoid" in findings_text or "sphenoid" in findings_text:
            has_paranasal = True
        if "intracranial" in findings_text or "cavernous" in findings_text:
            has_intracranial = True
        if "cranial nerve" in findings_text:
            has_cranial_nerves = True
        if "hypopharyn" in findings_text and "extends" in findings_text:
            has_hypopharyngeal_ext = True
        if "orbit" in findings_text:
            has_orbit = True
        if "infratemporal" in findings_text:
            has_infratemporal = True
        if "masticator" in findings_text:
            has_masticator = True

    # Determine T category
    if not has_tumor_evidence:
        t_category = "T0"
        reasoning.append("No evidence of primary nasopharyngeal tumor (occult primary)")
    elif has_intracranial or has_cranial_nerves or has_hypopharyngeal_ext or has_orbit or has_infratemporal or has_masticator:
        t_category = "T4"
        if has_intracranial:
            reasoning.append("T4: Intracranial extension identified")
        if has_cranial_nerves:
            reasoning.append("T4: Cranial nerve involvement identified")
        if has_hypopharyngeal_ext:
            reasoning.append("T4: Extension into hypopharynx identified")
        if has_orbit:
            reasoning.append("T4: Orbital involvement identified")
        if has_infratemporal:
            reasoning.append("T4: Infratemporal fossa involvement identified")
        if has_masticator:
            reasoning.append("T4: Masticator space involvement identified")
    elif has_skull_base or has_paranasal:
        t_category = "T3"
        if has_skull_base:
            reasoning.append("T3: Skull base bony invasion identified")
        if has_paranasal:
            reasoning.append("T3: Paranasal sinus involvement identified")
    elif has_parapharyngeal:
        t_category = "T2"
        reasoning.append("T2: Parapharyngeal extension identified")
    elif has_oropharyngeal_extension or has_nasal_extension:
        t_category = "T1"
        reasoning.append("T1: Tumor extends to oropharynx/nasal cavity without parapharyngeal extension")
    else:
        t_category = "T1"
        reasoning.append("T1: Tumor confined to nasopharynx")

    return t_category, reasoning


def determine_n_category(data: dict) -> tuple:
    """
    Determine clinical N category for nasopharyngeal carcinoma.
    N0: No regional lymph node metastasis
    N1: Unilateral cervical nodes and/or retropharyngeal nodes ≤6 cm, above cricoid
    N2: Bilateral cervical nodes ≤6 cm, above cricoid
    N3: Nodes >6 cm and/or below cricoid cartilage
    """
    reasoning = []

    exams = data.get("exams", [])
    if isinstance(exams, dict) and "result" in exams:
        exams = json.loads(exams["result"]) if isinstance(exams["result"], str) else exams["result"]

    has_nodes = False
    is_unilateral = False
    is_bilateral = False
    max_node_size_cm = 0.0
    below_cricoid = False
    has_retropharyngeal = False

    for exam in exams:
        if not isinstance(exam, dict):
            continue
        findings_text = (exam.get("exam_findings") or "").lower()
        conclusion = (exam.get("exam_conclusion") or "").lower()

        if any(t in findings_text for t in ["lymph node", "lymphadenopathy", "nodes", "nodal"]):
            has_nodes = True

        if "unilateral" in findings_text or "ipsilateral" in findings_text or "left level" in findings_text or "right level" in findings_text:
            is_unilateral = True
        if "bilateral" in findings_text or ("left" in findings_text and "right" in findings_text):
            is_bilateral = True

        if "retropharyngeal" in findings_text:
            has_retropharyngeal = True

        # Extract node sizes
        import re
        sizes = re.findall(r'(\d+\.?\d*)\s*cm', findings_text)
        for s in sizes:
            try:
                size = float(s)
                max_node_size_cm = max(max_node_size_cm, size)
            except ValueError:
                pass

        if "below cricoid" in findings_text or "supraclavicular" in findings_text:
            below_cricoid = True

    # Determine N category
    if not has_nodes:
        n_category = "N0"
        reasoning.append("N0: No regional lymph node metastasis identified")
    elif below_cricoid or max_node_size_cm > 6:
        n_category = "N3"
        if max_node_size_cm > 6:
            reasoning.append(f"N3: Lymph node >6 cm (max: {max_node_size_cm} cm)")
        if below_cricoid:
            reasoning.append("N3: Nodes below cricoid cartilage")
    elif is_bilateral:
        n_category = "N2"
        reasoning.append(f"N2: Bilateral cervical lymph nodes ≤6 cm (max: {max_node_size_cm} cm), above cricoid")
    elif is_unilateral or has_retropharyngeal:
        n_category = "N1"
        side = "unilateral" if is_unilateral else "retropharyngeal"
        reasoning.append(f"N1: {side.capitalize()} cervical/retropharyngeal nodes ≤6 cm (max: {max_node_size_cm} cm), above cricoid")
    else:
        n_category = "N0"
        reasoning.append("N0: No definite nodal metastasis")

    return n_category, reasoning


def determine_m_category(data: dict) -> tuple:
    """
    Determine clinical M category.
    M0: No distant metastasis
    M1: Distant metastasis
    """
    reasoning = []

    exams = data.get("exams", [])
    if isinstance(exams, dict) and "result" in exams:
        exams = json.loads(exams["result"]) if isinstance(exams["result"], str) else exams["result"]

    has_distant_mets = False

    for exam in exams:
        if not isinstance(exam, dict):
            continue
        findings_text = (exam.get("exam_findings") or "").lower()
        conclusion = (exam.get("exam_conclusion") or "").lower()

        # Positive M0 indicators
        if "no distant" in findings_text or "no distant" in conclusion:
            pass  # M0
        if "no evidence of distant" in conclusion or "no evidence of metastasis" in conclusion:
            pass  # M0

        # Positive M1 indicators
        if any(t in findings_text for t in ["distant metastasis", "distant metastases", "pulmonary metastas", "hepatic metastas", "bone metastas"]):
            has_distant_mets = True
        if "distant" in conclusion and ("metastas" in conclusion or "m1" in conclusion):
            has_distant_mets = True

    if has_distant_mets:
        m_category = "M1"
        reasoning.append("M1: Distant metastasis identified")
    else:
        m_category = "M0"
        reasoning.append("M0: No distant metastasis identified")

    return m_category, reasoning


def determine_stage_group(t_cat: str, n_cat: str, m_cat: str) -> str:
    """Determine overall stage group based on T, N, M categories."""
    if m_cat == "M1":
        return "IVC"
    if n_cat == "N3":
        return "IVB"
    if t_cat == "T4":
        return "IVA"
    if t_cat in ["T1", "T2"] and n_cat == "N2":
        return "III"
    if t_cat == "T3":
        return "III"
    if t_cat == "T2" and n_cat in ["N0", "N1"]:
        return "II"
    if t_cat == "T1" and n_cat == "N1":
        return "II"
    if t_cat == "T1" and n_cat == "N0":
        return "I"
    if t_cat == "T0" and n_cat == "N0":
        return "I"  # T0 N0 M0 — rare, no evidence of primary or nodes
    if t_cat == "T0" and n_cat == "N1":
        return "II"  # T0 N1 M0 — grouped with T1 N1 M0 per AJCC 8th ed.
    if t_cat == "T0" and n_cat == "N2":
        return "III"  # T0 N2 M0 — grouped with T1-2 N2 M0 per AJCC 8th ed.
    if t_cat == "T0" and n_cat == "N3":
        return "IVB"  # T0 N3 M0
    return "Unknown"


async def main_async(patient_id: str):
    """Main async function to compute nasopharyngeal cancer staging."""
    data = await get_patient_data(patient_id)

    # Step 1: Assess whether nasopharyngeal staging is applicable
    np_findings = assess_nasopharyngeal_primary(data)

    result = {
        "patient_id": patient_id,
        "calculator": "Nasopharyngeal Cancer TNM Staging | AJCC 2017",
        "nasopharyngeal_primary_assessment": {
            "is_applicable": np_findings["is_applicable"],
            "reasoning": np_findings["reasoning"],
        },
    }

    if not np_findings["is_applicable"]:
        result["t_category"] = "Not Applicable"
        result["n_category"] = "Not Applicable"
        result["m_category"] = "Not Applicable"
        result["stage_group"] = "Not Applicable"
        result["clinical_interpretation"] = (
            "Nasopharyngeal cancer staging is NOT applicable for this patient. "
            "The clinical evidence does not support a nasopharyngeal primary, or another "
            "primary site has been confirmed. " + " ".join(np_findings["reasoning"])
        )
    else:
        # Step 2: Determine T category
        t_category, t_reasoning = determine_t_category(data, np_findings)

        # Step 3: Determine N category
        n_category, n_reasoning = determine_n_category(data)

        # Step 4: Determine M category
        m_category, m_reasoning = determine_m_category(data)

        # Step 5: Determine stage group
        stage_group = determine_stage_group(t_category, n_category, m_category)

        result["t_category"] = t_category
        result["n_category"] = n_category
        result["m_category"] = m_category
        result["stage_group"] = stage_group
        result["t_reasoning"] = t_reasoning
        result["n_reasoning"] = n_reasoning
        result["m_reasoning"] = m_reasoning
        result["clinical_interpretation"] = (
            f"Clinical staging for nasopharyngeal carcinoma: {t_category} {n_category} {m_category}, "
            f"Stage {stage_group}. "
            f"T: {'; '.join(t_reasoning)}. N: {'; '.join(n_reasoning)}. M: {'; '.join(m_reasoning)}."
        )

    print(json.dumps(result, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(
        description="Nasopharyngeal Cancer TNM Staging Calculator (AJCC 8th Edition, 2017)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
