#!/usr/bin/env python3
"""
Nasopharyngeal Cancer TNM Staging Calculator
AJCC 8th Edition

Determines clinical TNM stage for nasopharyngeal carcinoma based on
EHR data including imaging findings, endoscopy, and pathology results.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


async def query_db(sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql}
        )
        # Parse the result
        if isinstance(result, str):
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            return parsed
        return result
    finally:
        await manager.cleanup()


def get_patient_data(patient_id: str) -> dict:
    """Retrieve all relevant examination and diagnostic data for nasopharyngeal staging."""
    # Query examination reports for imaging, endoscopy, and pathology
    sql = f"""
    SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion, exam_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY exam_time DESC
    """
    result = asyncio.run(query_db(sql))
    exams = result if isinstance(result, list) else []

    # Query diagnostic records
    sql2 = f"""
    SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_seq, diagnosis_time
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY diagnosis_time DESC
    """
    result2 = asyncio.run(query_db(sql2))
    diagnoses = result2 if isinstance(result2, list) else []

    # Query lab results for EBV
    sql3 = f"""
    SELECT test_item_name, test_result, unit, reference_range, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (test_item_name ILIKE '%EBV%' OR test_item_name ILIKE '%epstein%'
           OR test_item_name ILIKE '%vca%' OR test_item_name ILIKE '%na%')
    """
    result3 = asyncio.run(query_db(sql3))
    ebv_results = result3 if isinstance(result3, list) else []

    return {
        "exams": exams,
        "diagnoses": diagnoses,
        "ebv_results": ebv_results
    }


def determine_t_stage(data: dict) -> tuple:
    """
    Determine clinical T stage for nasopharyngeal carcinoma (AJCC 8th edition).

    T0: No evidence of primary tumor; EBV-positive cervical nodes with no identifiable primary
    T1: Tumor confined to nasopharynx, oropharynx, and/or nasal cavity WITHOUT parapharyngeal involvement
    T2: Parapharyngeal space and/or adjacent soft tissue involvement (medial/lateral pterygoid, prevertebral muscles)
    T3: Bony structures at skull base, cervical vertebra, pterygoid structures, and/or paranasal sinuses
    T4: Intracranial extension, cranial nerves, hypopharynx, orbit, parotid gland,
        extensive soft tissue beyond lateral surface of lateral pterygoid
    Tx: Primary tumor cannot be assessed

    Clinical note: When thorough workup (MRI, endoscopy, PET-CT) reveals no nasopharyngeal
    primary and cervical nodes are fully explained by other confirmed head and neck primaries,
    T0 is appropriate to indicate no evidence of nasopharyngeal primary after adequate assessment,
    even without EBV confirmation.
    """
    t_details = []
    has_nasopharyngeal_mass = False
    has_parapharyngeal_involvement = False
    has_adjacent_muscle_involvement = False
    has_bony_involvement = False
    has_intracranial_extension = False
    has_cranial_nerve_involvement = False
    has_hypopharynx_involvement = False
    has_orbit_involvement = False
    has_parotid_involvement = False
    has_extensive_soft_tissue = False
    ebv_positive = False
    no_primary_identified = False
    thorough_workup_performed = False

    # Check if thorough nasopharyngeal workup was done
    has_mri = False
    has_endoscopy = False
    has_pet = False
    for exam in data.get("exams", []):
        exam_type = (exam.get("exam_type", "") or "").lower()
        exam_item = (exam.get("exam_item_name", "") or "").lower()
        if "mri" in exam_type or "mri" in exam_item:
            has_mri = True
        if "endoscop" in exam_type or "endoscop" in exam_item or "panendoscop" in exam_item:
            has_endoscopy = True
        if "pet" in exam_type or "pet" in exam_item:
            has_pet = True
    thorough_workup_performed = has_mri and has_endoscopy and has_pet

    for exam in data.get("exams", []):
        findings = (exam.get("exam_findings", "") or "").lower()
        conclusion = (exam.get("exam_conclusion", "") or "").lower()
        exam_type = (exam.get("exam_type", "") or "").lower()
        combined = findings + " " + conclusion

        # Check for nasopharyngeal mass/tumor
        if "nasophary" in combined:
            if any(term in combined for term in ["mass", "tumor", "tumour", "lesion", "nodule", "thickening", "enhancing"]):
                if any(term in combined for term in ["no ", "without", "absent", "unremarkable", "negative", "no discrete"]):
                    no_primary_identified = True
                    t_details.append(f"{exam.get('exam_type')}: No nasopharyngeal mass identified")
                else:
                    has_nasopharyngeal_mass = True
                    t_details.append(f"{exam.get('exam_type')}: Nasopharyngeal mass/tumor identified")
            elif any(term in combined for term in ["no ", "without", "absent", "unremarkable", "negative", "no discrete", "no mucosal"]):
                no_primary_identified = True
                t_details.append(f"{exam.get('exam_type')}: No nasopharyngeal mass identified")

        # Check for parapharyngeal involvement
        if "parapharyngeal" in combined and not any(term in combined for term in ["no ", "without", "absent"]):
            has_parapharyngeal_involvement = True
            t_details.append(f"{exam.get('exam_type')}: Parapharyngeal involvement noted")

        # Check for adjacent muscle involvement (pterygoid, prevertebral)
        if any(term in combined for term in ["pterygoid muscle", "medial pterygoid", "lateral pterygoid", "prevertebral muscle"]):
            if not any(term in combined for term in ["no ", "without", "absent"]):
                has_adjacent_muscle_involvement = True
                t_details.append(f"{exam.get('exam_type')}: Adjacent muscle involvement noted")

        # Check for bony involvement
        if any(term in combined for term in ["skull base", "cervical vertebra", "pterygoid plate", "bony erosion", "bony invasion", "paranasal sinus"]):
            if not any(term in combined for term in ["no ", "without", "absent"]):
                has_bony_involvement = True
                t_details.append(f"{exam.get('exam_type')}: Bony involvement noted")

        # Check for intracranial extension
        if any(term in combined for term in ["intracranial", "cranial nerve"]):
            if not any(term in combined for term in ["no ", "without", "absent"]):
                has_intracranial_extension = True
                t_details.append(f"{exam.get('exam_type')}: Intracranial/cranial nerve involvement noted")

        # Check for T4 structures (orbit, hypopharynx, parotid, extensive soft tissue)
        if any(term in combined for term in ["orbit involvement", "orbital invasion"]):
            has_orbit_involvement = True
            t_details.append(f"{exam.get('exam_type')}: Orbital involvement noted")

        if any(term in combined for term in ["hypopharynx invasion", "hypopharyngeal extension"]):
            has_hypopharynx_involvement = True

    # Check EBV results
    for ebv in data.get("ebv_results", []):
        test_name = (ebv.get("test_item_name", "") or "").lower()
        result_val = (ebv.get("test_result", "") or "").lower()
        if "positive" in result_val or "detected" in result_val:
            ebv_positive = True
            t_details.append(f"EBV test ({test_name}): Positive")

    # Check if other confirmed head and neck primaries explain the presentation
    nodes_attributed_to_other_primary = False
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if any(term in diag_name for term in ["oropharyngeal", "laryngeal", "hypopharyngeal",
                                               "oral cavity", "parotid", "salivary"]):
            if any(term in diag_name for term in ["n1", "n2", "n3"]):
                nodes_attributed_to_other_primary = True

    # Determine T stage
    if has_intracranial_extension or has_cranial_nerve_involvement or has_orbit_involvement or has_parotid_involvement or has_extensive_soft_tissue:
        t_stage = "T4"
    elif has_bony_involvement:
        t_stage = "T3"
    elif has_parapharyngeal_involvement or has_adjacent_muscle_involvement:
        t_stage = "T2"
    elif has_nasopharyngeal_mass:
        t_stage = "T1"
    elif no_primary_identified and ebv_positive:
        t_stage = "T0"
        t_details.append("T0 assigned: EBV-positive cervical nodes but no visible nasopharyngeal primary")
    elif no_primary_identified and thorough_workup_performed and nodes_attributed_to_other_primary:
        t_stage = "T0"
        t_details.append("T0 assigned: Thorough workup (MRI, endoscopy, PET-CT) shows no nasopharyngeal primary;")
        t_details.append("  cervical nodes fully explained by other confirmed head and neck primaries")
        t_details.append("  (No EBV confirmation available, but adequate assessment supports T0 over Tx)")
    elif no_primary_identified:
        t_stage = "Tx"
        t_details.append("Tx assigned: No visible nasopharyngeal primary and no EBV confirmation available")
        t_details.append("  Consider EBV serology (VCA-IgA, EBV DNA) to clarify T category")
    else:
        t_stage = "Tx"
        t_details.append("Tx assigned: Insufficient information to assess nasopharyngeal primary")

    return t_stage, t_details


def determine_n_stage(data: dict) -> tuple:
    """
    Determine clinical N stage for nasopharyngeal carcinoma (AJCC 8th edition).

    N0: No regional lymph node metastasis
    N1: Unilateral cervical and/or unilateral or bilateral retropharyngeal node(s), <=6 cm, above caudal border of cricoid
    N2: Bilateral cervical node(s), <=6 cm, above caudal border of cricoid
    N3: Unilateral or bilateral cervical node(s), >6 cm and/or below the caudal border of cricoid

    Midline nodes are considered ipsilateral.

    Important: When no nasopharyngeal primary is identified and cervical nodes are
    attributable to another confirmed head and neck primary (e.g., oropharyngeal,
    laryngeal, hypopharyngeal), those nodes should NOT be assigned to the
    nasopharyngeal N category. N0 is appropriate for the nasopharynx in that scenario.
    """
    n_details = []
    has_cervical_nodes = False
    is_unilateral = False
    is_bilateral = False
    max_node_size_cm = 0.0
    nodes_below_cricoid = False
    retropharyngeal_nodes = False

    for exam in data.get("exams", []):
        findings = (exam.get("exam_findings", "") or "").lower()
        conclusion = (exam.get("exam_conclusion", "") or "").lower()
        combined = findings + " " + conclusion

        # Check for cervical lymph node involvement
        if any(term in combined for term in ["node", "lymph node", "nodal", "adenopathy", "lymphadenopathy"]):
            if any(term in combined for term in ["metastat", "positive", "malignant", "enlarged", "suspicious", "avid"]):
                has_cervical_nodes = True

                # Check laterality
                if "bilateral" in combined:
                    is_bilateral = True
                    n_details.append(f"{exam.get('exam_type')}: Bilateral cervical nodes noted")
                elif any(term in combined for term in ["ipsilateral", "right", "left", "unilateral"]):
                    is_unilateral = True
                    n_details.append(f"{exam.get('exam_type')}: Ipsilateral/unilateral cervical nodes noted")

                # Check for retropharyngeal nodes
                if "retropharyngeal" in combined:
                    retropharyngeal_nodes = True
                    n_details.append(f"{exam.get('exam_type')}: Retropharyngeal nodes noted")

                # Check for nodes below cricoid (supraclavicular / lower neck)
                if any(term in combined for term in ["below cricoid", "supraclavicular", "lower neck", "level iv", "level v"]):
                    nodes_below_cricoid = True
                    n_details.append(f"{exam.get('exam_type')}: Nodes potentially below cricoid cartilage")

                # Extract node sizes
                size_patterns = re.findall(r'(\d+\.?\d*)\s*(?:cm|mm)', combined)
                for size_str in size_patterns:
                    size_val = float(size_str)
                    if 'mm' in combined[max(0, combined.find(size_str)-5):combined.find(size_str)+len(size_str)+5]:
                        size_val = size_val / 10.0
                    max_node_size_cm = max(max_node_size_cm, size_val)

    # Also check diagnostic records for nodal info
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if any(term in diag_name for term in ["node", "nodal", "n1", "n2", "n3"]):
            n_details.append(f"Diagnosis: {diag.get('diagnosis_name')}")

    n_details.append(f"Maximum nodal size: {max_node_size_cm:.1f} cm")

    # Check if a nasopharyngeal primary exists (needed to attribute nodes)
    has_nasopharyngeal_primary = False
    for exam in data.get("exams", []):
        findings = (exam.get("exam_findings", "") or "").lower()
        conclusion = (exam.get("exam_conclusion", "") or "").lower()
        combined = findings + " " + conclusion
        if "nasophary" in combined:
            if any(term in combined for term in ["mass", "tumor", "tumour", "lesion", "nodule", "thickening", "enhancing"]):
                if not any(term in combined for term in ["no ", "without", "absent", "unremarkable", "negative", "no discrete"]):
                    has_nasopharyngeal_primary = True

    # Check if other confirmed head and neck primaries explain cervical nodes
    nodes_attributed_to_other_primary = False
    other_hnh_primaries = []
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if any(term in diag_name for term in ["oropharyngeal", "laryngeal", "hypopharyngeal",
                                               "oral cavity", "oral squamous", "tonsil",
                                               "tongue", "parotid", "salivary"]):
            if any(term in diag_name for term in ["n1", "n2", "n3", "nodal"]):
                nodes_attributed_to_other_primary = True
            other_hnh_primaries.append(diag.get("diagnosis_name", ""))

    # Determine N stage
    # Critical: If no nasopharyngeal primary is identified and cervical nodes
    # are attributable to another confirmed head and neck primary, assign N0 for nasopharynx
    if not has_nasopharyngeal_primary and nodes_attributed_to_other_primary:
        n_stage = "N0"
        n_details.append("Cervical nodes attributed to other confirmed head and neck primary(es); N0 for nasopharynx")
        for p in other_hnh_primaries:
            n_details.append(f"  - Other primary: {p}")
    elif not has_cervical_nodes:
        n_stage = "N0"
    elif max_node_size_cm > 6.0 or nodes_below_cricoid:
        n_stage = "N3"
    elif is_bilateral:
        n_stage = "N2"
    elif is_unilateral or retropharyngeal_nodes:
        n_stage = "N1"
    else:
        n_stage = "N1"
        n_details.append("Note: Nodal laterality not clearly specified, defaulting to N1")

    return n_stage, n_details, max_node_size_cm


def determine_m_stage(data: dict) -> tuple:
    """
    Determine clinical M stage for nasopharyngeal carcinoma.

    M0: No distant metastasis
    M1: Distant metastasis present

    Note: Nodes below the clavicle (mediastinum, infraclavicular, axilla, groin) are M1.
    Important: A pulmonary nodule characterized as a potential second primary lung cancer
    (rather than distant metastasis) should NOT be classified as M1 for the nasopharyngeal
    primary. Check diagnostic records and imaging conclusions for this distinction.
    """
    m_details = []
    has_distant_mets = False
    pulmonary_nodule_as_second_primary = False

    # First check diagnostic records for confirmed second primary lung cancer
    for diag in data.get("diagnoses", []):
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        if any(term in diag_name for term in ["primary lung", "lung cancer", "lung carcinoma"]):
            pulmonary_nodule_as_second_primary = True
            m_details.append(f"Diagnosis indicates separate primary lung cancer: {diag.get('diagnosis_name')}")

    for exam in data.get("exams", []):
        findings = (exam.get("exam_findings", "") or "").lower()
        conclusion = (exam.get("exam_conclusion", "") or "").lower()
        exam_type = (exam.get("exam_type", "") or "").lower()
        combined = findings + " " + conclusion

        # Check PET/CT for distant disease
        if "pet" in exam_type.lower() or "pet" in (exam.get("exam_item_name", "") or "").lower():
            # Check if pulmonary nodule is characterized as second primary
            if any(term in combined for term in ["second primary", "primary lung", "synchronous"]):
                pulmonary_nodule_as_second_primary = True
                m_details.append("PET/CT: Pulmonary nodule characterized as potential second primary, not metastasis")

            # Check for explicit negative statements about distant disease
            if any(term in combined for term in ["no distant", "no other distant", "no evidence of distant", "no distant metast"]):
                m_details.append("PET/CT: No distant metastases identified")
            elif any(term in combined for term in ["no hypermetabolic", "no additional distant"]):
                m_details.append("PET/CT: No additional distant hypermetabolic lesions")
            elif any(term in combined for term in ["distant metast", "distant disease"]):
                has_distant_mets = True
                m_details.append("PET/CT: Distant metastases identified")
            elif re.search(r'\bm1\b', combined):
                has_distant_mets = True
                m_details.append("PET/CT: Distant metastases identified")

        # Check CT chest for thoracic mets (only for dedicated CT chest/thorax exams, not PET/CT)
        exam_item = (exam.get("exam_item_name", "") or "").lower()
        is_ct_chest = ("chest" in exam_item or "thorax" in exam_item) and "pet" not in exam_type and "pet" not in exam_item
        if is_ct_chest or ("chest" in combined and "pet" not in exam_type):
            # Check if pulmonary nodule is characterized as primary lung cancer
            if any(term in combined for term in ["primary lung", "second primary", "lung malignancy"]):
                pulmonary_nodule_as_second_primary = True
                m_details.append("CT Chest: Pulmonary nodule characterized as potential primary lung malignancy")
            elif any(term in combined for term in ["no pulmonary", "no nodule", "no metast", "no thoracic", "no abnormal"]):
                m_details.append("CT Chest: No intrathoracic metastatic disease")
            elif any(term in combined for term in ["pulmonary metast", "thoracic metast", "lung metast"]):
                has_distant_mets = True
                m_details.append("CT Chest: Metastatic disease identified")
            elif any(term in combined for term in ["pulmonary nodule"]):
                m_details.append("CT Chest: Pulmonary nodule identified - characterization determines M stage")
            else:
                m_details.append("CT Chest: No intrathoracic metastatic disease")

    # If pulmonary nodule is characterized as second primary, override M1 flag
    if pulmonary_nodule_as_second_primary and has_distant_mets:
        has_distant_mets = False
        m_details.append("Pulmonary nodule classified as second primary lung cancer, not distant metastasis from nasopharynx")
    elif pulmonary_nodule_as_second_primary:
        m_details.append("No distant metastasis identified; pulmonary nodule represents separate primary")

    m_stage = "M1" if has_distant_mets else "M0"
    return m_stage, m_details


def determine_overall_stage(t_stage: str, n_stage: str, m_stage: str) -> str:
    """
    Determine overall prognostic stage group per AJCC 8th edition.

    Stage 0:  Tis, N0, M0
    Stage I:  T1, N0, M0
    Stage II: T0/T1, N1, M0; or T2, N0/N1, M0
    Stage III: T0/T1/T2, N2, M0; or T3, N0/N1/N2, M0
    Stage IVA: T4, Any N, M0; or Any T, N3, M0
    Stage IVB: Any T, Any N, M1
    """
    if m_stage == "M1":
        return "IVB"

    # T number extraction for comparison
    # Note: T0 is grouped with T1 for stage grouping per AJCC 8th edition
    def t_val(t):
        if t == "T0": return 1  # T0 grouped with T1 for staging
        if t == "Tx": return -1  # Unknown
        match = re.match(r'T(\d)', t)
        return int(match.group(1)) if match else -1

    def n_val(n):
        match = re.match(r'N(\d)', n)
        return int(match.group(1)) if match else -1

    tv = t_val(t_stage)
    nv = n_val(n_stage)

    # Stage I
    if tv == 1 and nv == 0:
        return "I"

    # Stage II
    if tv in [0, 1] and nv == 1:
        return "II"
    if tv == 2 and nv in [0, 1]:
        return "II"

    # Stage III
    if tv in [0, 1, 2] and nv == 2:
        return "III"
    if tv == 3 and nv in [0, 1, 2]:
        return "III"

    # Stage IVA
    if tv == 4:
        return "IVA"
    if nv == 3:
        return "IVA"

    # Default for Tx or unknown
    if tv == -1:
        return "Cannot be definitively staged (Tx)"

    return "Cannot be determined"


def main():
    parser = argparse.ArgumentParser(description="Nasopharyngeal Cancer TNM Staging (AJCC 8th Edition)")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    print(f"=" * 70)
    print(f"Nasopharyngeal Cancer TNM Staging (AJCC 8th Edition)")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 70)

    # Retrieve patient data
    data = get_patient_data(patient_id)

    # Determine T stage
    t_stage, t_details = determine_t_stage(data)
    print(f"\n--- T Stage Assessment ---")
    for detail in t_details:
        print(f"  - {detail}")
    print(f"  >>> Clinical T Stage: {t_stage}")

    # Determine N stage
    n_stage, n_details, max_node_size = determine_n_stage(data)
    print(f"\n--- N Stage Assessment ---")
    for detail in n_details:
        print(f"  - {detail}")
    print(f"  >>> Clinical N Stage: {n_stage}")

    # Determine M stage
    m_stage, m_details = determine_m_stage(data)
    print(f"\n--- M Stage Assessment ---")
    for detail in m_details:
        print(f"  - {detail}")
    print(f"  >>> Clinical M Stage: {m_stage}")

    # Determine overall stage
    overall_stage = determine_overall_stage(t_stage, n_stage, m_stage)
    print(f"\n--- Overall Stage ---")
    print(f"  Clinical Stage: {t_stage} {n_stage} {m_stage}")
    print(f"  Prognostic Stage Group: {overall_stage}")

    # Additional context
    print(f"\n--- Staging Notes ---")
    if t_stage == "T0":
        print("  - T0: No evidence of nasopharyngeal primary after thorough assessment.")
        if n_stage == "N0" and m_stage == "M0":
            print("  - T0 N0 M0: No nasopharyngeal primary identified; nodes explained by other H&N primaries.")
            print("  - This effectively rules out nasopharynx as a primary site.")
            print("  - Stage grouping: T0 N0 M0 = Stage I (grouped with T1 for staging)")
    elif t_stage == "Tx":
        print("  - No visible nasopharyngeal primary and no EBV serology available to assign T0.")
        print("  - T0 requires EBV-positive cervical nodes with no identifiable tumor.")
        print("  - Consider EBV serology (VCA-IgA, EBV DNA) to clarify T category.")

    if m_stage == "M0":
        print("  - M0 confirmed: No distant metastasis attributable to nasopharyngeal primary.")
        if any("second primary" in d.lower() or "separate primary" in d.lower() for d in m_details):
            print("  - Pulmonary nodule classified as potential second primary lung cancer,")
            print("    not as distant metastasis from nasopharynx.")

    print(f"\n" + "=" * 70)

    # Return structured result
    result = {
        "patient_id": patient_id,
        "t_stage": t_stage,
        "n_stage": n_stage,
        "m_stage": m_stage,
        "overall_stage": overall_stage,
        "max_node_size_cm": max_node_size,
        "t_details": t_details,
        "n_details": n_details,
        "m_details": m_details
    }
    print(f"\nStructured Result:")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
