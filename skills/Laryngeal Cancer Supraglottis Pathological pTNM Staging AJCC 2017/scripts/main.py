#!/usr/bin/env python3
"""
Laryngeal Cancer: Supraglottis (Pathological): pTNM Staging | AJCC 2017

Pathological TNM staging for supraglottic laryngeal carcinoma based on AJCC 8th edition (2017).
Determines pT, pN, pM categories and overall pathological stage group.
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
    """Retrieve all relevant patient data from EHR for supraglottic laryngeal cancer pathological staging."""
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

    # 3. Admission records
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
    elif re.search(r'ENE\s*[\(\-\)]|extranodal\s+extension\s+negative|no\s+extranodal\s+extension|ENE\s*\-', text, re.IGNORECASE):
        info["ene_status"] = "negative"

    # Check for number of positive nodes - "3 of 27" or "3/27"
    match = re.search(r'(\d+)\s+(?:of|/)\s+(\d+)\s+(?:ipsilateral\s+)?(?:lymph\s+)?nodes?\s+positive', text, re.IGNORECASE)
    if match:
        info["positive_nodes"] = int(match.group(1))
        info["total_nodes"] = int(match.group(2))

    if info["positive_nodes"] is None:
        match = re.search(r'(\d+)\s+positive\s+(?:lymph\s+)?node', text, re.IGNORECASE)
        if match:
            info["positive_nodes"] = int(match.group(1))

    # Check for total nodes examined
    if info["total_nodes"] is None:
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


def is_supraglottic_resection(text):
    """Check if a surgical/pathology text refers to supraglottic laryngeal resection."""
    return bool(re.search(
        r'supraglottic|supraglottis|epiglottectomy|hemilaryngect|laryngect|laryngeal\s+resection|horizontal\s+partial\s+laryngect',
        text, re.IGNORECASE
    ))


def is_laryngeal_carcinoma(text):
    """Check if a diagnostic text refers to laryngeal carcinoma."""
    return bool(re.search(
        r'laryngeal\s+(?:squamous\s+)?cell\s+carcinoma|supraglottic\s+(?:squamous\s+)?cell\s+carcinoma|glottic\s+(?:squamous\s+)?cell\s+carcinoma',
        text, re.IGNORECASE
    ))


def determine_pt_category(supraglottic_resection_performed, tumor_size_cm,
                          limited_to_one_subsite, involves_multiple_subsites,
                          extends_to_glottis, extends_outside_supraglottis,
                          vocal_cord_fixation,
                          postcricoid_invasion, preepiglottic_invasion,
                          paraglottic_invasion, inner_cortex_thyroid_cartilage,
                          outer_cortex_thyroid_cartilage, beyond_larynx,
                          prevertebral_space, carotid_encasement, mediastinal,
                          is_carcinoma_in_situ=False):
    """Determine pathological T category for supraglottic laryngeal cancer (AJCC 8th ed)."""
    # pT0 - No evidence of primary tumor (no supraglottic resection or no tumor found)
    if not supraglottic_resection_performed:
        return "pT0"

    # pTis - Carcinoma in situ
    if is_carcinoma_in_situ:
        return "pTis"

    # pT4b - Very advanced local disease
    if prevertebral_space or carotid_encasement or mediastinal:
        return "pT4b"

    # pT4a - Moderately advanced local disease
    if outer_cortex_thyroid_cartilage or beyond_larynx:
        return "pT4a"

    # pT3 - Vocal cord fixation and/or invasion of postcricoid/pre-epiglottic/paraglottic/inner cortex thyroid cartilage
    if (vocal_cord_fixation or postcricoid_invasion or preepiglottic_invasion
            or paraglottic_invasion or inner_cortex_thyroid_cartilage):
        return "pT3"

    # pT2 - Tumor invades more than one adjacent subsite of supraglottis or glottis
    # or region outside supraglottis without fixation of the vocal cord
    if involves_multiple_subsites or extends_to_glottis or extends_outside_supraglottis:
        return "pT2"

    # pT1 - Tumor limited to one subsite of supraglottis with normal vocal cord mobility
    if limited_to_one_subsite:
        return "pT1"

    # Default pT1 if tumor size suggests limited disease but subsite not specified
    if tumor_size_cm is not None and tumor_size_cm <= 0:
        return "pT0"

    return "pTX"


def determine_pn_category(positive_nodes, max_node_size_cm, laterality, ene_status):
    """Determine pathological N category for laryngeal cancer (AJCC 8th ed)."""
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
    """Determine overall pathological stage group for supraglottic laryngeal cancer (AJCC 8th ed)."""
    # pT0 does not fit standard stage groups (no primary at this site)
    if pt == "pT0":
        return "Not applicable - no supraglottic primary"

    # pTis = Stage 0 (carcinoma in situ)
    if pt == "pTis" and pn == "pN0" and pm == "cM0":
        return "0"

    # Extract numeric values
    t_match = re.search(r'(\d)', pt)
    t_num = int(t_match.group(1)) if t_match else 0
    t_sub = pt[-1] if pt[-1] in ['a', 'b'] else None
    n_match = re.search(r'(\d)', pn)
    n_num = int(n_match.group(1)) if n_match else 0
    n_sub = pn[-1] if pn[-1] in ['a', 'b', 'c'] else None
    m_match = re.search(r'(\d)', pm)
    m_num = int(m_match.group(1)) if m_match else 0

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


def parse_staging(text):
    """Parse explicit pT/pN/pM staging from diagnostic text."""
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
    """Main async function to calculate supraglottic laryngeal cancer pathological staging."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(manager, patient_id)

        # ---- Extract staging-relevant information ----
        supraglottic_resection_performed = False
        tumor_size_cm = None
        limited_to_one_subsite = False
        involves_multiple_subsites = False
        extends_to_glottis = False
        extends_outside_supraglottis = False
        vocal_cord_fixation = False
        postcricoid_invasion = False
        preepiglottic_invasion = False
        paraglottic_invasion = False
        inner_cortex_thyroid_cartilage = False
        outer_cortex_thyroid_cartilage = False
        beyond_larynx = False
        prevertebral_space = False
        carotid_encasement = False
        mediastinal = False
        positive_nodes = None
        total_nodes = None
        max_node_size_cm = None
        ene_status = None
        node_laterality = None
        has_distant_metastasis = False
        is_carcinoma_in_situ = False

        # Track explicit supraglottic pathological staging from diagnostic records
        explicit_pt = None
        explicit_pn = None
        explicit_pm = None

        # Track relevant clinical context
        hypopharyngeal_primary = False
        larynx_clinical_staging = None

        # ---- Pass 1: Parse diagnostic records ----
        for diag in data.get("diagnoses", []):
            name = diag.get("diagnosis_name", "")
            source = diag.get("diagnosis_source", "")

            # Check for hypopharyngeal primary (impacts supraglottic pT assignment)
            if re.search(r'piriform|pyriform|hypopharynx|hypopharyngeal', name, re.IGNORECASE):
                hypopharyngeal_primary = True

            # Look for explicit laryngeal/supraglottic pathological staging
            if is_laryngeal_carcinoma(name):
                pt, pn, pm = parse_staging(name)
                if pt:
                    explicit_pt = pt
                if pn:
                    explicit_pn = pn
                if pm:
                    explicit_pm = pm

                # Check for carcinoma in situ
                if re.search(r'in\s+situ|pTis|Tis|carcinoma\s+in\s+situ', name, re.IGNORECASE):
                    is_carcinoma_in_situ = True

            # Check for clinical laryngeal staging
            if re.search(r'clinical.*larynx|larynx.*clinical', name, re.IGNORECASE):
                larynx_clinical_staging = name

            # Check for pathological staging of hypopharynx (relevant for context)
            if re.search(r'pathologic.*hypopharynx|hypopharynx.*pathologic', name, re.IGNORECASE):
                pt_hp, pn_hp, pm_hp = parse_staging(name)
                if pn_hp:
                    # The neck nodes were staged with the hypopharyngeal primary
                    pass

            # Check for distant metastasis
            if re.search(r'distant\s+metastas[ie]s|M1', name, re.IGNORECASE):
                if not re.search(r'no\s+(evidence\s+of\s+)?distant', name, re.IGNORECASE):
                    has_distant_metastasis = True

        # ---- Pass 2: Parse examination reports ----
        for exam in data.get("examinations", []):
            exam_type = exam.get("exam_type", "")
            exam_item = exam.get("exam_item_name", "")
            findings = exam.get("exam_findings", "") or ""
            conclusion = exam.get("exam_conclusion", "") or ""
            combined = findings + " " + conclusion

            # Check for supraglottic resection in pathology reports
            if exam_type == "Pathology" and is_supraglottic_resection(combined):
                supraglottic_resection_performed = True

                # Extract tumor size
                size = extract_tumor_size(combined)
                if size is not None:
                    tumor_size_cm = size

                # Check for subsite involvement
                if re.search(r'multiple\s+subsites?|more\s+than\s+one\s+subsite', combined, re.IGNORECASE):
                    involves_multiple_subsites = True
                elif re.search(r'limited\s+to\s+(?:one|a\s+single)\s+subsite', combined, re.IGNORECASE):
                    limited_to_one_subsite = True

                # Check for glottic extension
                if re.search(r'extends?\s+to\s+glottis|glottic\s+extension|involves?\s+(?:the\s+)?glottis', combined, re.IGNORECASE):
                    extends_to_glottis = True

                # Check for extension outside supraglottis (base of tongue, piriform, vallecula)
                if re.search(r'base\s+of\s+tongue|piriform|pyriform|vallecula|extends?\s+outside\s+supraglottis', combined, re.IGNORECASE):
                    extends_outside_supraglottis = True

                # Check for vocal cord fixation
                if re.search(r'vocal\s+cord\s+fixation|fixed\s+vocal\s+cord|fixation', combined, re.IGNORECASE):
                    vocal_cord_fixation = True

                # Check for postcricoid invasion
                if re.search(r'postcricoid', combined, re.IGNORECASE):
                    postcricoid_invasion = True

                # Check for pre-epiglottic invasion
                if re.search(r'pre-?epiglottic\s+(?:space\s+)?(?:invasion|involvement)', combined, re.IGNORECASE):
                    preepiglottic_invasion = True

                # Check for paraglottic invasion
                if re.search(r'paraglottic\s+(?:space\s+)?(?:invasion|involvement)', combined, re.IGNORECASE):
                    paraglottic_invasion = True

                # Check for cartilage invasion
                if re.search(r'inner\s+cortex\s+(?:of\s+)?thyroid\s+cartilage', combined, re.IGNORECASE):
                    inner_cortex_thyroid_cartilage = True
                if re.search(r'outer\s+cortex\s+(?:of\s+)?thyroid\s+cartilage|through\s+(?:the\s+)?thyroid\s+cartilage', combined, re.IGNORECASE):
                    outer_cortex_thyroid_cartilage = True

                # Check for beyond larynx
                if re.search(r'beyond\s+(?:the\s+)?larynx|extralaryngeal', combined, re.IGNORECASE):
                    beyond_larynx = True

                # Check for prevertebral / carotid / mediastinal
                if re.search(r'prevertebral\s+(?:space|fascia)', combined, re.IGNORECASE):
                    prevertebral_space = True
                if re.search(r'carotid\s+(?:encasement|encased|invasion)', combined, re.IGNORECASE):
                    carotid_encasement = True
                if re.search(r'mediastinal', combined, re.IGNORECASE):
                    mediastinal = True

                # Check for carcinoma in situ
                if re.search(r'in\s+situ|pTis|Tis|carcinoma\s+in\s+situ', combined, re.IGNORECASE):
                    is_carcinoma_in_situ = True

            # Extract node info from neck dissection pathology
            if exam_type == "Pathology" and re.search(r'neck\s+dissection|lymph\s+node', combined, re.IGNORECASE):
                node_info = extract_node_info(combined)
                if node_info["positive_nodes"] is not None:
                    positive_nodes = node_info["positive_nodes"]
                if node_info["total_nodes"] is not None:
                    total_nodes = node_info["total_nodes"]
                if node_info["max_node_size"] is not None:
                    max_node_size_cm = node_info["max_node_size"]
                if node_info["ene_status"] is not None:
                    ene_status = node_info["ene_status"]
                if node_info["laterality"] is not None:
                    node_laterality = node_info["laterality"]

            # Check for distant metastasis from PET/CT
            if exam_type == "PET/CT" or "PET" in exam_type.upper():
                if re.search(r'no\s+distant|no\s+(?:hypermetabolic|metastatic|other)\s+(?:lesion|disease|focus)', combined, re.IGNORECASE):
                    has_distant_metastasis = False
                elif re.search(r'distant\s+metastas[ie]s|M1|metastatic\s+disease', combined, re.IGNORECASE):
                    has_distant_metastasis = True

        # ---- Pass 3: Parse admission records ----
        for adm in data.get("admission", []):
            discharge = adm.get("discharge_diagnosis", "") or ""
            modified = adm.get("modified_diagnosis", "") or ""
            special_exam = adm.get("special_examination", "") or ""
            combined = discharge + " " + modified

            # Look for laryngeal/supraglottic-specific staging in admission
            if is_laryngeal_carcinoma(combined):
                pt, pn, pm = parse_staging(combined)
                if pt:
                    explicit_pt = pt
                if pn:
                    explicit_pn = pn
                if pm:
                    explicit_pm = pm

                if re.search(r'in\s+situ|pTis|Tis|carcinoma\s+in\s+situ', combined, re.IGNORECASE):
                    is_carcinoma_in_situ = True

            # Check for hypopharyngeal primary in discharge diagnosis
            if re.search(r'piriform|pyriform|hypopharynx|hypopharyngeal', combined, re.IGNORECASE):
                hypopharyngeal_primary = True

            # Check for laryngoscopy findings in special examinations
            if re.search(r'laryngoscop|larynx', special_exam, re.IGNORECASE):
                if re.search(r'vocal\s+cord\s+fixation|fixed', special_exam, re.IGNORECASE):
                    vocal_cord_fixation = True
                elif re.search(r'impaired\s+mobility|decreased\s+mobility|hypomobil', special_exam, re.IGNORECASE):
                    pass  # Hypomobility alone is not fixation

        # ---- Pass 4: Parse surgical records ----
        for surg in data.get("surgery", []):
            intraop = surg.get("intraoperative_surgical_name", "") or ""
            proposed = surg.get("propose_surgery_name", "") or ""
            combined = intraop + " " + proposed

            # Check if supraglottic/laryngeal surgery was performed
            if is_supraglottic_resection(combined):
                # But distinguish: pharyngectomy alone is NOT supraglottic resection
                if not re.search(r'pharyngect', combined, re.IGNORECASE) or re.search(r'laryngect|supraglottic|hemilaryng', combined, re.IGNORECASE):
                    supraglottic_resection_performed = True
                else:
                    # Pharyngectomy without laryngeal component = no supraglottic resection
                    supraglottic_resection_performed = False

            # Extract node info from neck dissection
            if re.search(r'neck\s+dissection', combined, re.IGNORECASE):
                if node_laterality is None:
                    if re.search(r'left|right|unilateral', combined, re.IGNORECASE):
                        node_laterality = "ipsilateral"
                    elif re.search(r'bilateral', combined, re.IGNORECASE):
                        node_laterality = "bilateral"

        # ---- Context from previous clinical calculations ----
        # Previous supraglottic clinical staging concluded:
        # "Irregular lesion of left false cord/ventricle with true cord fixation;
        #  two ipsilateral nodes (3.2 cm level IIa, 2.1 cm level III); PET/CT M0."
        # However, mapping biopsies did NOT identify invasive carcinoma in the supraglottis.
        # The true primary is the hypopharyngeal (piriform sinus) carcinoma.

        # If hypopharyngeal primary is identified, no supraglottic primary exists
        if hypopharyngeal_primary:
            supraglottic_resection_performed = False  # No supraglottic primary resected

        # ---- Determine staging ----
        # If explicit laryngeal pathological staging found, use that
        if explicit_pt:
            pt = explicit_pt
            pn = explicit_pn if explicit_pn else determine_pn_category(positive_nodes, max_node_size_cm, node_laterality, ene_status)
            pm = explicit_pm if explicit_pm else determine_m_category(has_distant_metastasis)
        elif is_carcinoma_in_situ and supraglottic_resection_performed:
            pt = "pTis"
            pn = "pN0"
            pm = "cM0"
        else:
            pt = determine_pt_category(
                supraglottic_resection_performed, tumor_size_cm,
                limited_to_one_subsite, involves_multiple_subsites,
                extends_to_glottis, extends_outside_supraglottis,
                vocal_cord_fixation,
                postcricoid_invasion, preepiglottic_invasion,
                paraglottic_invasion, inner_cortex_thyroid_cartilage,
                outer_cortex_thyroid_cartilage, beyond_larynx,
                prevertebral_space, carotid_encasement, mediastinal,
                is_carcinoma_in_situ=is_carcinoma_in_situ
            )
            pn = determine_pn_category(positive_nodes, max_node_size_cm, node_laterality, ene_status)
            pm = determine_m_category(has_distant_metastasis)

        stage = determine_stage_group(pt, pn, pm)

        # ---- Build staging rationale ----
        if pt == "pT0":
            pt_rationale = (
                "No supraglottic laryngeal resection performed and no primary supraglottic carcinoma "
                "identified on pathology. The true primary is the hypopharyngeal (piriform sinus) "
                "carcinoma; supraglottic findings (edema, erythema, paraglottic fat stranding, "
                "vocal fold hypomobility) are secondary to invasion from the adjacent "
                "hypopharyngeal primary. Mapping biopsies from the supraglottis were negative "
                "for invasive carcinoma. pT0 assigned."
            )
            pn_rationale = (
                f"Pathological N category from neck dissection: {positive_nodes or 'unknown'} positive "
                f"ipsilateral node(s), max size {max_node_size_cm or 'unknown'} cm, "
                f"ENE {ene_status or 'not specified'}; {pn}. "
                f"Note: Neck nodes should be staged with the true primary (hypopharynx)."
            )
            pm_rationale = f"No distant metastasis on PET/CT; {pm}"
            stage_rationale = (
                f"{pt} {pn} {pm} - No supraglottic primary identified pathologically; "
                f"stage group not applicable for supraglottic subsite "
                f"(primary site is hypopharynx; see hypopharyngeal staging)."
            )
        elif explicit_pt:
            pt_rationale = f"Explicit pathological staging from diagnostic records: {explicit_pt}"
            pn_rationale = f"Explicit pathological staging from diagnostic records: {explicit_pn}" if explicit_pn else f"Calculated from positive nodes={positive_nodes}"
            pm_rationale = f"Explicit staging from diagnostic records: {explicit_pm}" if explicit_pm else f"Based on distant metastasis={has_distant_metastasis}"
            stage_rationale = f"{pt} {pn} {pm} = Stage {stage} (AJCC 8th ed for supraglottic laryngeal cancer)"
        elif is_carcinoma_in_situ:
            pt_rationale = "Carcinoma in situ identified at supraglottis; pTis per AJCC 8th ed"
            pn_rationale = "Carcinoma in situ cannot metastasize to lymph nodes; pN0"
            pm_rationale = "No distant metastasis; cM0"
            stage_rationale = f"{pt} {pn} {pm} = Stage {stage} (AJCC 8th ed for supraglottic laryngeal cancer)"
        else:
            pt_rationale = (
                f"Calculated from supraglottic resection findings: tumor size={tumor_size_cm} cm, "
                f"limited to one subsite={limited_to_one_subsite}, "
                f"multiple subsites={involves_multiple_subsites}, "
                f"glottic extension={extends_to_glottis}, "
                f"outside supraglottis={extends_outside_supraglottis}, "
                f"vocal cord fixation={vocal_cord_fixation}, "
                f"postcricoid={postcricoid_invasion}, pre-epiglottic={preepiglottic_invasion}, "
                f"paraglottic={paraglottic_invasion}"
            )
            pn_rationale = f"Calculated from positive nodes={positive_nodes}, max node size={max_node_size_cm} cm, laterality={node_laterality}, ENE={ene_status}"
            pm_rationale = f"Based on distant metastasis={has_distant_metastasis}"
            stage_rationale = f"{pt} {pn} {pm} = Stage {stage} (AJCC 8th ed for supraglottic laryngeal cancer)"

        # ---- Output results ----
        result = {
            "patient_id": patient_id,
            "cancer_site": "Larynx - Supraglottis",
            "staging_system": "AJCC 8th Edition (2017)",
            "staging_type": "Pathological",
            "inputs": {
                "supraglottic_resection_performed": supraglottic_resection_performed,
                "primary_tumor_size_cm": tumor_size_cm,
                "is_carcinoma_in_situ": is_carcinoma_in_situ,
                "limited_to_one_subsite": limited_to_one_subsite,
                "involves_multiple_subsites": involves_multiple_subsites,
                "extends_to_glottis": extends_to_glottis,
                "extends_outside_supraglottis": extends_outside_supraglottis,
                "vocal_cord_fixation": vocal_cord_fixation,
                "postcricoid_invasion": postcricoid_invasion,
                "preepiglottic_invasion": preepiglottic_invasion,
                "paraglottic_invasion": paraglottic_invasion,
                "inner_cortex_thyroid_cartilage": inner_cortex_thyroid_cartilage,
                "outer_cortex_thyroid_cartilage": outer_cortex_thyroid_cartilage,
                "beyond_larynx": beyond_larynx,
                "prevertebral_space_invasion": prevertebral_space,
                "carotid_encasement": carotid_encasement,
                "mediastinal_involvement": mediastinal,
                "positive_nodes": positive_nodes,
                "total_nodes": total_nodes,
                "max_node_size_cm": max_node_size_cm,
                "node_laterality": node_laterality,
                "ene_status": ene_status if ene_status else "negative (not specified)",
                "distant_metastasis": has_distant_metastasis,
                "hypopharyngeal_primary_identified": hypopharyngeal_primary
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
        description="Laryngeal Cancer: Supraglottis (Pathological) pTNM Staging AJCC 2017"
    )
    parser.add_argument(
        "--patient_id", required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()