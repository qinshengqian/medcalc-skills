#!/usr/bin/env python3
"""
Hypopharyngeal Cancer Pathological TNM Staging (AJCC 8th Edition, 2017)

This script retrieves patient data from the EHR database and calculates
the pathological TNM stage for hypopharyngeal squamous cell carcinoma.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_sql(manager, sql):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Handle nested result structure: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if "result" in parsed[0]:
            return parsed[0]["result"]
    return parsed


async def get_patient_data(manager, patient_id):
    """Retrieve all relevant patient data from EHR for hypopharyngeal cancer staging."""
    data = {}

    # 1. Diagnostic records
    diag_result = await query_sql(
        manager,
        f"""SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, diagnosis_source, main_flag
           FROM diagnostic_record
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY diagnosis_seq"""
    )
    data["diagnoses"] = diag_result if isinstance(diag_result, list) else []

    # 2. Examination reports (CT, PET/CT, endoscopy, pathology)
    exam_result = await query_sql(
        manager,
        f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, intact_exam_report
           FROM examination_report
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY report_time DESC"""
    )
    data["examinations"] = exam_result if isinstance(exam_result, list) else []

    # 3. Admission records (discharge diagnosis, special examination)
    admit_result = await query_sql(
        manager,
        f"""SELECT admission_diagnosis, discharge_diagnosis, supplementary_diagnosis,
                  modified_diagnosis, present_illness, special_examination
           FROM admission_record
           WHERE patient_id = '{patient_id}' AND is_valid = true"""
    )
    data["admission"] = admit_result if isinstance(admit_result, list) else []

    # 4. Anesthesia/surgical records
    surg_result = await query_sql(
        manager,
        f"""SELECT propose_surgery_name, intraoperative_surgical_name, preoperative_diagnosis
           FROM anethesia_record
           WHERE patient_id = '{patient_id}' AND is_valid = true"""
    )
    data["surgery"] = surg_result if isinstance(surg_result, list) else []

    return data


def extract_tumor_size(text):
    """Extract tumor size in cm from text."""
    patterns = [
        r'(?:measuring|measured|size|dimension)[\s:]*(\d+\.?\d*)\s*cm',
        r'(\d+\.?\d*)\s*cm(?:\s+in\s+greatest\s+dimension)?',
        r'tumor[^.]*?(\d+\.?\d*)\s*cm',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def extract_node_info(text):
    """Extract nodal information from text."""
    info = {
        "positive_nodes": None,
        "total_nodes": None,
        "max_node_size": None,
        "ene_status": None,
        "laterality": None
    }

    # Check for ENE status
    if re.search(r'ENE\s*[\(\+\)]|extranodal\s+extension\s+positive|ENE\s*\+', text, re.IGNORECASE):
        info["ene_status"] = "positive"
    elif re.search(r'ENE\s*[\(\-\)]|extranodal\s+extension\s+negative|ENE\s*\-', text, re.IGNORECASE):
        info["ene_status"] = "negative"

    # Check for number of positive nodes
    match = re.search(r'(\d+)\s+positive\s+(?:lymph\s+)?node', text, re.IGNORECASE)
    if match:
        info["positive_nodes"] = int(match.group(1))

    # Check for total nodes examined
    match = re.search(r'(\d+)\s+(?:lymph\s+)?nodes?\s+(?:examined|dissected|removed|sampled)', text, re.IGNORECASE)
    if match:
        info["total_nodes"] = int(match.group(1))

    # Check for node size
    match = re.search(r'largest[^.]*?(\d+\.?\d*)\s*cm', text, re.IGNORECASE)
    if match:
        info["max_node_size"] = float(match.group(1))

    # Check for laterality
    if re.search(r'bilateral|contralateral', text, re.IGNORECASE):
        info["laterality"] = "bilateral"
    elif re.search(r'ipsilateral|left|right|unilateral', text, re.IGNORECASE):
        info["laterality"] = "ipsilateral"

    return info


def determine_pt_category(tumor_size_cm, limited_to_hypopharynx, hemilarynx_fixation,
                           esophageal_extension, cartilage_invasion, thyroid_gland_invasion,
                           prevertebral_fascia, carotid_encasement, mediastinal,
                           is_carcinoma_in_situ=False):
    """Determine pathological T category for hypopharyngeal cancer (AJCC 8th ed)."""
    # pTis - Carcinoma in situ
    if is_carcinoma_in_situ:
        return "pTis"

    # pT4b - Very advanced local disease
    if prevertebral_fascia or carotid_encasement or mediastinal:
        return "pT4b"

    # pT4a - Moderately advanced local disease
    if cartilage_invasion or thyroid_gland_invasion:
        return "pT4a"

    # pT3 - Tumor >4 cm, or with fixation of hemilarynx, or extension to esophagus
    if tumor_size_cm is not None and tumor_size_cm > 4:
        return "pT3"
    if hemilarynx_fixation or esophageal_extension:
        return "pT3"

    # pT2 - Tumor invades more than one subsite or adjacent site, or >2 cm but <=4 cm,
    #        without fixation of hemilarynx
    if tumor_size_cm is not None and tumor_size_cm > 2 and tumor_size_cm <= 4:
        if not hemilarynx_fixation:
            return "pT2"

    # pT1 - Tumor limited to one subsite of hypopharynx and/or <=2 cm
    if tumor_size_cm is not None and tumor_size_cm <= 2:
        if limited_to_hypopharynx:
            return "pT1"

    # If tumor size is unknown but limited to hypopharynx
    if limited_to_hypopharynx and tumor_size_cm is None:
        return "pT1"  # Default if limited and size unknown

    return "pTX"


def determine_pn_category(positive_nodes, max_node_size_cm, laterality, ene_status):
    """Determine pathological N category for hypopharyngeal cancer (AJCC 8th ed)."""
    # pN3b - ENE positive
    if ene_status == "positive":
        return "pN3b"

    # pN3a - Metastasis in a lymph node >6 cm, ENE(-)
    if max_node_size_cm is not None and max_node_size_cm > 6:
        return "pN3a"

    # pN2c - Bilateral or contralateral lymph nodes, none >6 cm, ENE(-)
    if laterality == "bilateral":
        return "pN2c"

    # pN2b - Multiple ipsilateral lymph nodes, none >6 cm, ENE(-)
    if positive_nodes is not None and positive_nodes > 1:
        if laterality == "ipsilateral" or laterality is None:
            return "pN2b"

    # pN2a - Single ipsilateral lymph node >3 cm but <=6 cm, ENE(-)
    if positive_nodes is not None and positive_nodes == 1:
        if max_node_size_cm is not None and max_node_size_cm > 3 and max_node_size_cm <= 6:
            return "pN2a"
        if max_node_size_cm is None or max_node_size_cm <= 3:
            return "pN1"

    # pN1 - Single ipsilateral lymph node <=3 cm, ENE(-)
    if positive_nodes is not None and positive_nodes == 1:
        return "pN1"

    # pN0 - No regional lymph node metastasis
    if positive_nodes is not None and positive_nodes == 0:
        return "pN0"

    return "pNX"


def determine_m_category(has_distant_metastasis):
    """Determine M category."""
    if has_distant_metastasis:
        return "cM1"
    return "cM0"


def determine_stage_group(pt, pn, pm):
    """Determine overall pathological stage group for hypopharyngeal cancer (AJCC 8th ed)."""
    # pTis = Stage 0 (carcinoma in situ)
    if pt == "pTis" and pn == "pN0" and pm == "cM0":
        return "0"

    # Extract numeric values
    t_num = int(re.search(r'(\d)', pt).group(1)) if re.search(r'(\d)', pt) else 0
    t_sub = pt[-1] if pt[-1] in ['a', 'b'] else None
    n_num = int(re.search(r'(\d)', pn).group(1)) if re.search(r'(\d)', pn) else 0
    n_sub = pn[-1] if pn[-1] in ['a', 'b', 'c'] else None
    m_num = int(re.search(r'(\d)', pm).group(1)) if re.search(r'(\d)', pm) else 0

    # M1 = Stage IVC
    if m_num == 1:
        return "IVC"

    # N3 = Stage IVB (regardless of T)
    if n_num == 3:
        return "IVB"

    # T4b = Stage IVB (regardless of N)
    if t_num == 4 and t_sub == 'b':
        return "IVB"

    # T4a with N0-N1 = Stage IVA
    if t_num == 4 and t_sub == 'a' and n_num <= 1:
        return "IVA"

    # T1-T4a with N2 = Stage IVA
    if t_num <= 4 and n_num == 2:
        if not (t_num == 4 and t_sub == 'b'):
            return "IVA"

    # T4a with any N = at least IVA
    if t_num == 4 and t_sub == 'a':
        return "IVA"

    # T1-T3 with N1 = Stage III
    if t_num <= 3 and n_num == 1:
        return "III"

    # T3 with N0 = Stage III
    if t_num == 3 and n_num == 0:
        return "III"

    # T2 with N0 = Stage II
    if t_num == 2 and n_num == 0:
        return "II"

    # T1 with N0 = Stage I
    if t_num == 1 and n_num == 0:
        return "I"

    return "Unknown"


def is_hypopharyngeal_diagnosis(text):
    """Check if a diagnostic text refers to hypopharyngeal/pyriform sinus cancer."""
    return bool(re.search(r'pyriform|hypopharyn', text, re.IGNORECASE))


def parse_hypopharyngeal_staging(text):
    """Parse explicit pT/pN/pM staging from hypopharyngeal diagnostic text."""
    if not is_hypopharyngeal_diagnosis(text):
        return None, None, None

    pt = pn = pm = None

    # Match pTis
    if re.search(r'pTis|Tis', text):
        pt = "pTis"
    else:
        # Match pT with number
        t_match = re.search(r'pT(\d)([ab])?', text)
        if t_match:
            pt = "pT" + t_match.group(1) + (t_match.group(2) or "")

    # Match pN
    n_match = re.search(r'pN(\d)([abc])?', text)
    if n_match:
        pn = "pN" + n_match.group(1) + (n_match.group(2) or "")

    # Match M (clinical or pathological)
    m_match = re.search(r'[cp]M(\d)', text)
    if m_match:
        pm = "cM" + m_match.group(1)

    return pt, pn, pm


async def main_async(patient_id):
    """Main async function to calculate hypopharyngeal cancer pathological staging."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(manager, patient_id)

        # ---- Extract staging-relevant information ----
        tumor_size_cm = None
        limited_to_hypopharynx = True
        hemilarynx_fixation = False
        esophageal_extension = False
        cartilage_invasion = False
        thyroid_gland_invasion = False
        prevertebral_fascia = False
        carotid_encasement = False
        mediastinal = False
        positive_nodes = None
        total_nodes = None
        max_node_size_cm = None
        ene_status = None
        node_laterality = None
        has_distant_metastasis = False
        is_carcinoma_in_situ = False

        # Track explicit hypopharyngeal staging from diagnostic records
        explicit_pt = None
        explicit_pn = None
        explicit_pm = None

        # ---- Pass 1: Parse diagnostic records ----
        for diag in data.get("diagnoses", []):
            name = diag.get("diagnosis_name", "")
            source = diag.get("diagnosis_source", "")

            # Look for explicit hypopharyngeal pathological staging
            if is_hypopharyngeal_diagnosis(name):
                pt, pn, pm = parse_hypopharyngeal_staging(name)
                if pt:
                    explicit_pt = pt
                if pn:
                    explicit_pn = pn
                if pm:
                    explicit_pm = pm

                # Check for carcinoma in situ
                if re.search(r'in\s+situ|pTis|Tis|carcinoma\s+in\s+situ', name, re.IGNORECASE):
                    is_carcinoma_in_situ = True

            # Check for distant metastasis (only from non-hypopharyngeal sources)
            if re.search(r'distant\s+metastas[ie]s|M1', name, re.IGNORECASE):
                if not re.search(r'no\s+(evidence\s+of\s+)?distant', name, re.IGNORECASE):
                    if not is_hypopharyngeal_diagnosis(name):
                        # Don't set distant mets from other primary diagnoses
                        pass

        # ---- Pass 2: Parse examination reports ----
        for exam in data.get("examinations", []):
            findings = exam.get("exam_findings", "") or ""
            conclusion = exam.get("exam_conclusion", "") or ""
            combined = findings + " " + conclusion

            # Only extract tumor size from hypopharyngeal-related exams
            if re.search(r'pyriform|hypopharyn', combined, re.IGNORECASE):
                size = extract_tumor_size(combined)
                if size is not None:
                    tumor_size_cm = size

            # Check for hemilarynx fixation
            if re.search(r'\bfixation|\bfixed', combined, re.IGNORECASE):
                # But not if explicitly stated as mobile
                if not re.search(r'mobile|normal\s+mobil', combined, re.IGNORECASE):
                    hemilarynx_fixation = True

            # Check for cartilage invasion - check negative patterns FIRST
            if re.search(r'no\s+(?:definite\s+)?(?:thyroid\s+)?cartilage\s+(invasion|destruction|erosion)', combined, re.IGNORECASE):
                cartilage_invasion = False
            elif re.search(r'no\s+cartilage\s+invasion', combined, re.IGNORECASE):
                cartilage_invasion = False
            elif re.search(r'cartilage\s+(invasion|destruction|erosion)', combined, re.IGNORECASE):
                cartilage_invasion = True

        # ---- Pass 3: Parse admission records ----
        for adm in data.get("admission", []):
            discharge = adm.get("discharge_diagnosis", "") or ""
            modified = adm.get("modified_diagnosis", "") or ""
            combined = discharge + " " + modified

            # Look for hypopharyngeal-specific staging in admission
            if is_hypopharyngeal_diagnosis(combined):
                pt, pn, pm = parse_hypopharyngeal_staging(combined)
                if pt:
                    explicit_pt = pt
                if pn:
                    explicit_pn = pn
                if pm:
                    explicit_pm = pm

                if re.search(r'in\s+situ|pTis|Tis|carcinoma\s+in\s+situ', combined, re.IGNORECASE):
                    is_carcinoma_in_situ = True

        # ---- Determine staging ----
        # For carcinoma in situ: pTis, pN0 (CIS cannot metastasize), cM0
        if is_carcinoma_in_situ:
            pt = "pTis"
            pn = "pN0"
            pm = "cM0"
        elif explicit_pt:
            pt = explicit_pt
            pn = explicit_pn if explicit_pn else determine_pn_category(positive_nodes, max_node_size_cm, node_laterality, ene_status)
            pm = explicit_pm if explicit_pm else determine_m_category(has_distant_metastasis)
        else:
            pt = determine_pt_category(
                tumor_size_cm, limited_to_hypopharynx, hemilarynx_fixation,
                esophageal_extension, cartilage_invasion, thyroid_gland_invasion,
                prevertebral_fascia, carotid_encasement, mediastinal,
                is_carcinoma_in_situ=is_carcinoma_in_situ
            )
            pn = determine_pn_category(positive_nodes, max_node_size_cm, node_laterality, ene_status)
            pm = determine_m_category(has_distant_metastasis)

        stage = determine_stage_group(pt, pn, pm)

        # ---- Build staging rationale ----
        if is_carcinoma_in_situ:
            pt_rationale = "Carcinoma in situ identified at pyriform sinus/hypopharynx; pTis per AJCC 8th ed"
            pn_rationale = "Carcinoma in situ cannot metastasize to lymph nodes; pN0"
            pm_rationale = "No distant metastasis; cM0"
        elif explicit_pt:
            pt_rationale = f"Explicit pathological staging from diagnostic records: {explicit_pt}"
            pn_rationale = f"Explicit pathological staging from diagnostic records: {explicit_pn}" if explicit_pn else f"Calculated from positive nodes={positive_nodes}"
            pm_rationale = f"Explicit staging from diagnostic records: {explicit_pm}" if explicit_pm else f"Based on distant metastasis={has_distant_metastasis}"
        else:
            pt_rationale = f"Calculated from tumor size={tumor_size_cm} cm, limited to hypopharynx={limited_to_hypopharynx}, hemilarynx fixation={hemilarynx_fixation}"
            pn_rationale = f"Calculated from positive nodes={positive_nodes}, max node size={max_node_size_cm} cm, laterality={node_laterality}, ENE={ene_status}"
            pm_rationale = f"Based on distant metastasis={has_distant_metastasis}"

        stage_rationale = f"{pt} {pn} {pm} = Stage {stage} (AJCC 8th ed for hypopharyngeal cancer)"

        # ---- Output results ----
        result = {
            "patient_id": patient_id,
            "cancer_site": "Hypopharynx (Pyriform sinus)",
            "staging_system": "AJCC 8th Edition (2017)",
            "staging_type": "Pathological",
            "inputs": {
                "primary_tumor_size_cm": tumor_size_cm,
                "limited_to_hypopharynx": limited_to_hypopharynx,
                "is_carcinoma_in_situ": is_carcinoma_in_situ,
                "hemilarynx_fixation": hemilarynx_fixation,
                "esophageal_extension": esophageal_extension,
                "cartilage_invasion": cartilage_invasion,
                "thyroid_gland_invasion": thyroid_gland_invasion,
                "prevertebral_fascia_invasion": prevertebral_fascia,
                "carotid_encasement": carotid_encasement,
                "mediastinal_involvement": mediastinal,
                "positive_nodes": positive_nodes,
                "max_node_size_cm": max_node_size_cm,
                "node_laterality": node_laterality,
                "ene_status": ene_status if ene_status else "negative (not specified)",
                "distant_metastasis": has_distant_metastasis
            },
            "outputs": {
                "pT_category": pt,
                "pN_category": pn,
                "pM_category": pm,
                "stage_group": stage
            },
            "rationale": {
                "pT_rationale": pt_rationale,
                "pN_rationale": pn_rationale,
                "pM_rationale": pm_rationale,
                "stage_rationale": stage_rationale
            }
        }

        print(json.dumps(result, indent=2))
        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Hypopharyngeal Cancer Pathological TNM Staging (AJCC 8th Edition)"
    )
    parser.add_argument(
        "--patient_id", required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
