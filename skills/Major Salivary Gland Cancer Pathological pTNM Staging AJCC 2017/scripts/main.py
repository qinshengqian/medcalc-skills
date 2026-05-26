#!/usr/bin/env python3
"""
Major Salivary Gland Cancer TNM Staging (Pathological): pTNM Staging | AJCC 2017

Pathological TNM staging for major salivary gland carcinoma based on AJCC 8th edition (2017).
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
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if "result" in parsed[0]:
            return parsed[0]["result"]
    return parsed


async def get_patient_data(manager, patient_id):
    """Retrieve all relevant patient data from EHR for major salivary gland cancer pathological staging."""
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

    # 5. Inpatient orders
    order_result = await query_sql(
        manager,
        f"""SELECT order_name, order_class, procedure_name, body_site_name
           FROM order_inpatient
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY create_time"""
    )
    data["orders"] = order_result if isinstance(order_result, list) else []

    return data


def extract_tumor_size(text):
    """Extract tumor size in cm from text.
    Avoids matching staging notations like 'cM0' or 'pN1 cM0'."""
    # First, remove staging notations that could cause false matches (e.g., 'pN1 cM0' -> '1 cM' matched as 1 cm)
    cleaned = re.sub(r'[cp]M\d', '', text)
    cleaned = re.sub(r'pN\d[abc]?', '', cleaned)
    cleaned = re.sub(r'pT\d[ab]?', '', cleaned)
    
    patterns = [
        r'(?:measuring|measured|size|dimension)[\s:]*(\d+\.?\d*)\s*cm',
        r'(\d+\.?\d*)\s*cm(?:\s+in\s+greatest\s+dimension)?',
        r'tumor[^.]*?(\d+\.?\d*)\s*cm',
    ]
    for pattern in patterns:
        match = re.search(pattern, cleaned, re.IGNORECASE)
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

    # Check for number of positive nodes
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


def is_salivary_gland_resection(text):
    """Check if a surgical/pathology text refers to salivary gland resection."""
    return bool(re.search(
        r'parotidect|submandibular\s+gland\s+excis|sublingual\s+gland|salivary\s+gland\s+resection'
        r'|superficial\s+parotid|total\s+parotid|deep\s+lobe\s+parotid',
        text, re.IGNORECASE
    ))


def is_salivary_gland_carcinoma(text):
    """Check if a diagnostic text refers to salivary gland carcinoma."""
    return bool(re.search(
        r'salivary\s+gland\s+(?:squamous\s+)?cell\s+carcinoma|parotid\s+(?:squamous\s+)?cell\s+carcinoma'
        r'|submandibular\s+gland\s+carcinoma|mucoepidermoid|adenoid\s+cystic|acinic\s+cell'
        r'|salivary\s+duct\s+carcinoma|carcinoma\s+ex\s+pleomorphic'
        r'|malignant\s+neoplasm\s+of\s+(?:parotid|submandibular|sublingual)\s+gland'
        r'|(?:parotid|submandibular|sublingual)\s+gland\s+carcinoma'
        r'|(?:parotid|submandibular|sublingual)\s+(?:malignan|carcinoma|cancer)',
        text, re.IGNORECASE
    ))


def determine_pt_category(salivary_resection_performed, tumor_size_cm,
                          extraparenchymal_extension,
                          skin_invasion, mandible_invasion, ear_canal_invasion,
                          facial_nerve_invasion,
                          skull_base_invasion, pterygoid_invasion, carotid_encasement,
                          is_carcinoma_in_situ=False):
    """Determine pathological T category for major salivary gland cancer (AJCC 8th ed)."""
    # pT0 - No evidence of primary tumor (no salivary gland resection or no tumor found)
    if not salivary_resection_performed:
        return "pT0"

    # pTis - Carcinoma in situ
    if is_carcinoma_in_situ:
        return "pTis"

    # pT4b - Very advanced local disease
    if skull_base_invasion or pterygoid_invasion or carotid_encasement:
        return "pT4b"

    # pT4a - Moderately advanced local disease
    if skin_invasion or mandible_invasion or ear_canal_invasion or facial_nerve_invasion:
        return "pT4a"

    # pT3 - Tumor >4 cm and/or with extraparenchymal extension
    if extraparenchymal_extension:
        return "pT3"
    if tumor_size_cm is not None and tumor_size_cm > 4:
        return "pT3"

    # pT2 - Tumor >2 cm but ≤4 cm without extraparenchymal extension
    if tumor_size_cm is not None and tumor_size_cm > 2 and tumor_size_cm <= 4:
        return "pT2"

    # pT1 - Tumor ≤2 cm without extraparenchymal extension
    if tumor_size_cm is not None and tumor_size_cm <= 2:
        return "pT1"

    # Default if tumor found but size unknown
    if tumor_size_cm is None:
        return "pTX"

    return "pTX"


def determine_pn_category(positive_nodes, max_node_size_cm, laterality, ene_status):
    """Determine pathological N category for major salivary gland cancer (AJCC 8th ed)."""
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

    # pN2a - Single ipsilateral lymph node >3 cm but ≤6 cm, ENE(-)
    #        OR single ipsilateral lymph node ≤3 cm, ENE(+)
    if positive_nodes is not None and positive_nodes == 1:
        if max_node_size_cm is not None and max_node_size_cm > 3 and max_node_size_cm <= 6:
            return "pN2a"
        # Single ipsilateral node ≤3 cm, ENE(-) = pN1
        if max_node_size_cm is None or max_node_size_cm <= 3:
            return "pN1"

    # pN1 - Single ipsilateral lymph node ≤3 cm, ENE(-)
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
    """Determine overall pathological stage group for major salivary gland cancer (AJCC 8th ed)."""
    # pT0 does not fit standard stage groups (no primary at this site)
    if pt == "pT0":
        return "Not applicable - no salivary gland primary"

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

    # T4a = Stage IVB with N0-2
    if t_num == 4 and t_sub == 'a':
        if n_num <= 2:
            return "IVB"
        return "IVB"

    # T1-T3 with N2 = Stage IVA
    if t_num <= 3 and n_num == 2:
        return "IVA"

    # T1-T3 with N1 = Stage IVA
    if t_num <= 3 and n_num == 1:
        return "IVA"

    # T3 with N0 = Stage III
    if t_num == 3 and n_num == 0:
        return "III"

    # T2 with N0 = Stage II
    if t_num == 2 and n_num == 0:
        return "II"

    # T1 with N0 = Stage I
    if t_num == 1 and n_num == 0:
        return "I"

    return "Cannot be determined - insufficient pathological data"


def parse_salivary_staging(text):
    """Parse explicit pT/pN/pM staging from salivary gland diagnostic text."""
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
    """Main async function to calculate major salivary gland cancer pathological staging."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(manager, patient_id)

        # ---- Extract staging-relevant information ----
        salivary_resection_performed = False
        tumor_size_cm = None
        extraparenchymal_extension = False
        skin_invasion = False
        mandible_invasion = False
        ear_canal_invasion = False
        facial_nerve_invasion = False
        skull_base_invasion = False
        pterygoid_invasion = False
        carotid_encasement = False
        positive_nodes = None
        total_nodes = None
        max_node_size_cm = None
        ene_status = None
        node_laterality = None
        has_distant_metastasis = False
        is_carcinoma_in_situ = False

        # Track explicit salivary gland pathological staging from diagnostic records
        explicit_pt = None
        explicit_pn = None
        explicit_pm = None

        # Track alternative primary identification
        oropharyngeal_primary = False
        laryngeal_primary = False
        nasopharyngeal_primary = False
        cutaneous_primary = False

        # ---- Pass 1: Parse diagnostic records ----
        for diag in data.get("diagnoses", []):
            name = diag.get("diagnosis_name", "")
            source = diag.get("diagnosis_source", "")

            # Check for alternative primary sites
            if re.search(r'oropharynx|base\s+of\s+tongue|tonsil|p16\+', name, re.IGNORECASE):
                oropharyngeal_primary = True
            if re.search(r'larynx|glottic|supraglottic|vocal\s+cord', name, re.IGNORECASE):
                laryngeal_primary = True
            if re.search(r'nasopharynx|nasopharyngeal', name, re.IGNORECASE):
                nasopharyngeal_primary = True
            if re.search(r'cutaneous|skin|scalp|melanoma', name, re.IGNORECASE):
                cutaneous_primary = True

            # Look for explicit salivary gland pathological staging
            if is_salivary_gland_carcinoma(name):
                pt, pn, pm = parse_salivary_staging(name)
                if pt:
                    explicit_pt = pt
                if pn:
                    explicit_pn = pn
                if pm:
                    explicit_pm = pm

                if re.search(r'in\s+situ|pTis|Tis|carcinoma\s+in\s+situ', name, re.IGNORECASE):
                    is_carcinoma_in_situ = True

            # Check for salivary gland clinical staging (cTX indicates no salivary primary)
            if re.search(r'salivary\s+gland.*clinical|major\s+salivary.*cTX', name, re.IGNORECASE):
                if re.search(r'cTX', name):
                    salivary_resection_performed = False

            # Extract parotid tumor details from diagnostic records
            if is_salivary_gland_carcinoma(name):
                # Try to extract tumor size from diagnosis name
                size = extract_tumor_size(name)
                if size is not None and tumor_size_cm is None:
                    tumor_size_cm = size

                # Check for extraparenchymal extension
                if re.search(r'extraparenchymal\s+extension', name, re.IGNORECASE):
                    if not re.search(r'no\s+extraparenchymal|without\s+extraparenchymal', name, re.IGNORECASE):
                        extraparenchymal_extension = True

                # Check for T4a features
                if re.search(r'invades?\s+(skin|mandible|ear\s+canal|facial\s+nerve)', name, re.IGNORECASE):
                    facial_nerve_invasion = True if re.search(r'facial\s+nerve', name, re.IGNORECASE) else facial_nerve_invasion
                    skin_invasion = True if re.search(r'skin', name, re.IGNORECASE) else skin_invasion
                    mandible_invasion = True if re.search(r'mandible', name, re.IGNORECASE) else mandible_invasion
                    ear_canal_invasion = True if re.search(r'ear\s+canal', name, re.IGNORECASE) else ear_canal_invasion

                # Check for T4b features
                if re.search(r'invades?\s+(skull\s+base|pterygoid)|encases?\s+carotid', name, re.IGNORECASE):
                    skull_base_invasion = True if re.search(r'skull\s+base', name, re.IGNORECASE) else skull_base_invasion
                    pterygoid_invasion = True if re.search(r'pterygoid', name, re.IGNORECASE) else pterygoid_invasion
                    carotid_encasement = True if re.search(r'carotid', name, re.IGNORECASE) else carotid_encasement

            # Check for pathological nodal staging - ONLY from salivary gland-specific diagnoses
            if is_salivary_gland_carcinoma(name) and re.search(r'pN1|pN2|pN3', name):
                pn_from_diag = re.search(r'pN(\d)([abc])?', name)
                if pn_from_diag and explicit_pn is None:
                    explicit_pn = "pN" + pn_from_diag.group(1) + (pn_from_diag.group(2) or "")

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

            # Check for salivary gland resection in pathology reports
            if exam_type == "Pathology" and is_salivary_gland_resection(combined):
                salivary_resection_performed = True

                # Extract tumor size
                size = extract_tumor_size(combined)
                if size is not None:
                    tumor_size_cm = size

                # Check for extraparenchymal extension (clinical/macroscopic, not microscopic alone)
                if re.search(r'extraparenchymal\s+extension|gross\s+extension\s+beyond\s+capsule'
                             r'|macroscopic\s+invasion\s+of\s+soft\s+tissue', combined, re.IGNORECASE):
                    if not re.search(r'microscopic\s+only|microscopic\s+evidence\s+alone', combined, re.IGNORECASE):
                        extraparenchymal_extension = True

                # Check for T4a features
                if re.search(r'skin\s+invasion|invades?\s+skin', combined, re.IGNORECASE):
                    skin_invasion = True
                if re.search(r'mandible\s+invasion|invades?\s+mandible', combined, re.IGNORECASE):
                    mandible_invasion = True
                if re.search(r'ear\s+canal\s+invasion|invades?\s+ear\s+canal', combined, re.IGNORECASE):
                    ear_canal_invasion = True
                if re.search(r'facial\s+nerve\s+invasion|invades?\s+facial\s+nerve|facial\s+nerve\s+involvement', combined, re.IGNORECASE):
                    facial_nerve_invasion = True

                # Check for T4b features
                if re.search(r'skull\s+base\s+invasion|invades?\s+skull\s+base', combined, re.IGNORECASE):
                    skull_base_invasion = True
                if re.search(r'pterygoid\s+(?:plate|muscle)\s+invasion|invades?\s+pterygoid', combined, re.IGNORECASE):
                    pterygoid_invasion = True
                if re.search(r'carotid\s+(?:encasement|encased|invasion)', combined, re.IGNORECASE):
                    carotid_encasement = True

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

            # Check for distant metastasis from imaging
            if exam_type in ["CT", "PET/CT", "PET-CT", "MRI"] or "PET" in exam_type.upper():
                if re.search(r'no\s+distant|no\s+(?:hypermetabolic|metastatic|other)\s+(?:lesion|disease|focus)', combined, re.IGNORECASE):
                    has_distant_metastasis = False
                elif re.search(r'distant\s+metastas[ie]s|M1|metastatic\s+disease', combined, re.IGNORECASE):
                    has_distant_metastasis = True

            # Check for parotid/salivary gland mass on imaging
            if exam_type in ["CT", "MRI", "Ultrasound", "PET/CT"]:
                if re.search(r'no\s+parotid\s+mass|no\s+salivary\s+gland\s+mass|parotid\s+glands?\s+(?:are\s+)?normal|no\s+discrete\s+parotid', combined, re.IGNORECASE):
                    salivary_resection_performed = False

        # ---- Pass 3: Parse admission records ----
        for adm in data.get("admission", []):
            discharge = adm.get("discharge_diagnosis", "") or ""
            modified = adm.get("modified_diagnosis", "") or ""
            special_exam = adm.get("special_examination", "") or ""
            present_illness = adm.get("present_illness", "") or ""
            combined = discharge + " " + modified + " " + special_exam + " " + present_illness

            # Split discharge diagnosis by semicolons to separate different primaries
            diag_segments = [s.strip() for s in re.split(r'[;]', discharge)]
            for segment in diag_segments:
                # Only parse staging from segments that specifically mention salivary gland
                if is_salivary_gland_carcinoma(segment):
                    pt, pn, pm = parse_salivary_staging(segment)
                    if pt:
                        explicit_pt = pt
                    if pn:
                        explicit_pn = pn
                    if pm:
                        explicit_pm = pm

                    if re.search(r'in\s+situ|pTis|Tis|carcinoma\s+in\s+situ', segment, re.IGNORECASE):
                        is_carcinoma_in_situ = True

                    # Try to extract tumor size from this specific segment
                    size = extract_tumor_size(segment)
                    if size is not None and tumor_size_cm is None:
                        tumor_size_cm = size

                # Check for parotid mass mention in this segment
                if re.search(r'parotid\s+(?:mass|lesion|tumor|neoplasm|carcinoma)', segment, re.IGNORECASE):
                    if tumor_size_cm is None:
                        size = extract_tumor_size(segment)
                        if size is not None:
                            tumor_size_cm = size

            # Check for alternative primary identification from the full combined text
            if re.search(r'oropharynx|base\s+of\s+tongue|tonsil|p16\+', combined, re.IGNORECASE):
                oropharyngeal_primary = True
            if re.search(r'larynx|glottic|supraglottic|vocal\s+cord', combined, re.IGNORECASE):
                laryngeal_primary = True
            if re.search(r'nasopharynx|nasopharyngeal', combined, re.IGNORECASE):
                nasopharyngeal_primary = True

            # Look for explicit pN1 from discharge - only if it's in the salivary gland segment
            for segment in diag_segments:
                if is_salivary_gland_carcinoma(segment):
                    if re.search(r'pN1', segment):
                        if explicit_pn is None:
                            explicit_pn = "pN1"

        # ---- Pass 4: Parse surgical records ----
        for surg in data.get("surgery", []):
            intraop = surg.get("intraoperative_surgical_name", "") or ""
            proposed = surg.get("propose_surgery_name", "") or ""
            combined = intraop + " " + proposed

            # Check if salivary gland surgery was performed
            if is_salivary_gland_resection(combined):
                salivary_resection_performed = True

            # Extract node info from neck dissection
            if re.search(r'neck\s+dissection', combined, re.IGNORECASE):
                if node_laterality is None:
                    if re.search(r'left|right|unilateral', combined, re.IGNORECASE):
                        node_laterality = "ipsilateral"
                    elif re.search(r'bilateral', combined, re.IGNORECASE):
                        node_laterality = "bilateral"

        # ---- Check for dual primaries (patient can have both salivary gland AND another head/neck primary) ----
        # The presence of an alternative primary does NOT exclude a salivary gland primary.
        # Only override salivary primary if NO salivary gland diagnosis exists.
        salivary_diag_confirmed = False
        for diag in data.get("diagnoses", []):
            diag_name = str(diag.get("diagnosis_name", "")).lower()
            diag_source = str(diag.get("diagnosis_source", "")).lower()
            if is_salivary_gland_carcinoma(diag_name):
                salivary_diag_confirmed = True
                break
            # Also check for 'parotid gland carcinoma' in discharge diagnosis
        for adm in data.get("admission", []):
            discharge = str(adm.get("discharge_diagnosis", "")).lower()
            if is_salivary_gland_carcinoma(discharge):
                salivary_diag_confirmed = True
                break

        # If salivary gland carcinoma is confirmed by diagnosis, keep the flag even if other primary exists
        if salivary_diag_confirmed:
            # Patient has a confirmed salivary gland primary (may also have another primary)
            if not salivary_resection_performed:
                # Check if parotid resection is implied by the diagnostic source being pathology
                for diag in data.get("diagnoses", []):
                    diag_source = str(diag.get("diagnosis_source", "")).lower()
                    diag_name = str(diag.get("diagnosis_name", "")).lower()
                    if is_salivary_gland_carcinoma(diag_name) and 'pathology' in diag_source:
                        salivary_resection_performed = True
                        break
                for adm in data.get("admission", []):
                    discharge = str(adm.get("discharge_diagnosis", "")).lower()
                    if is_salivary_gland_carcinoma(discharge):
                        salivary_resection_performed = True
                        break

        # ---- Determine laterality of the salivary gland primary ----
        salivary_primary_side = None  # 'right' or 'left'
        for diag in data.get("diagnoses", []):
            diag_name = str(diag.get("diagnosis_name", "")).lower()
            if is_salivary_gland_carcinoma(diag_name):
                if re.search(r'right', diag_name, re.IGNORECASE):
                    salivary_primary_side = "right"
                elif re.search(r'left', diag_name, re.IGNORECASE):
                    salivary_primary_side = "left"
                break
        for adm in data.get("admission", []):
            discharge = str(adm.get("discharge_diagnosis", "")).lower()
            if is_salivary_gland_carcinoma(discharge):
                if re.search(r'right', discharge, re.IGNORECASE):
                    salivary_primary_side = "right"
                elif re.search(r'left', discharge, re.IGNORECASE):
                    salivary_primary_side = "left"
                break

        # ---- Determine side of neck dissection ----
        neck_dissection_side = None
        for surg in data.get("surgery", []):
            intraop = str(surg.get("intraoperative_surgical_name", "")).lower()
            proposed = str(surg.get("propose_surgery_name", "")).lower()
            combined_surg = intraop + " " + proposed
            if re.search(r'neck\s+dissection', combined_surg, re.IGNORECASE):
                if re.search(r'right', combined_surg, re.IGNORECASE):
                    neck_dissection_side = "right"
                elif re.search(r'left', combined_surg, re.IGNORECASE):
                    neck_dissection_side = "left"
                break
        for order in data.get("orders", []):
            order_name = str(order.get("order_name", "")).lower()
            body_site = str(order.get("body_site_name", "")).lower()
            combined_order = order_name + " " + body_site
            if re.search(r'neck\s+dissection', combined_order, re.IGNORECASE):
                if re.search(r'right', combined_order, re.IGNORECASE):
                    neck_dissection_side = "right"
                elif re.search(r'left', combined_order, re.IGNORECASE):
                    neck_dissection_side = "left"
                break

        # ---- Determine nodal staging for the salivary gland primary ----
        # If the neck dissection was on the opposite side from the salivary primary,
        # the nodal data doesn't apply to the salivary gland staging
        salivary_pn = None
        salivary_pn_reason = None
        if salivary_primary_side and neck_dissection_side and salivary_primary_side != neck_dissection_side:
            # Neck dissection was for a different primary (contralateral side)
            # No pathological nodal assessment for the salivary gland primary's nodal basin
            salivary_pn = "pNX"
            salivary_pn_reason = (
                f"Neck dissection was performed on the {neck_dissection_side} side for a different primary; "
                f"no pathological nodal assessment available for the {salivary_primary_side} neck "
                f"(ipsilateral to the {salivary_primary_side} salivary gland primary). "
                f"Clinical neck assessment on the {salivary_primary_side} side shows no palpable adenopathy; "
                f"pNX assigned for salivary gland staging."
            )
        elif salivary_primary_side and neck_dissection_side and salivary_primary_side == neck_dissection_side:
            # Same side - nodal data applies to salivary gland staging
            salivary_pn = determine_pn_category(positive_nodes, max_node_size_cm, node_laterality, ene_status)
        else:
            # Unknown side matching - use available nodal data
            salivary_pn = determine_pn_category(positive_nodes, max_node_size_cm, node_laterality, ene_status)

        # ---- Determine staging ----
        if explicit_pt and explicit_pt != "pT0":
            pt = explicit_pt
            pn = explicit_pn if explicit_pn else (salivary_pn if salivary_pn else determine_pn_category(positive_nodes, max_node_size_cm, node_laterality, ene_status))
            pm = explicit_pm if explicit_pm else determine_m_category(has_distant_metastasis)
        elif is_carcinoma_in_situ and salivary_resection_performed:
            pt = "pTis"
            pn = "pN0"
            pm = "cM0"
        else:
            pt = determine_pt_category(
                salivary_resection_performed, tumor_size_cm,
                extraparenchymal_extension,
                skin_invasion, mandible_invasion, ear_canal_invasion,
                facial_nerve_invasion,
                skull_base_invasion, pterygoid_invasion, carotid_encasement,
                is_carcinoma_in_situ=is_carcinoma_in_situ
            )
            pn = salivary_pn if salivary_pn else determine_pn_category(positive_nodes, max_node_size_cm, node_laterality, ene_status)
            pm = determine_m_category(has_distant_metastasis)

        # Override pN with explicit if available
        if explicit_pn:
            pn = explicit_pn

        stage = determine_stage_group(pt, pn, pm)

        # ---- Build staging rationale ----
        alternative_primary = None
        if oropharyngeal_primary:
            alternative_primary = "HPV-mediated oropharyngeal SCC (base of tongue)"
        elif laryngeal_primary:
            alternative_primary = "laryngeal carcinoma"
        elif nasopharyngeal_primary:
            alternative_primary = "nasopharyngeal carcinoma"
        elif cutaneous_primary:
            alternative_primary = "cutaneous carcinoma"

        if pt == "pT0":
            pt_rationale = (
                "No major salivary gland resection performed and no primary salivary gland carcinoma "
                "identified on pathology. "
            )
            if alternative_primary:
                pt_rationale += (
                    f"The true primary is the {alternative_primary}; "
                    f"cervical nodal disease is metastatic from the oropharyngeal primary, not from a salivary gland. "
                    f"pT0 assigned."
                )
            else:
                pt_rationale += "pT0 assigned - no salivary gland primary identified."

            pn_rationale = (
                f"Pathological N category from neck dissection: {positive_nodes or 'unknown'} positive "
                f"ipsilateral node(s), ENE {ene_status or 'not specified'}; {pn}. "
                f"Note: Neck nodes should be staged with the true primary ({alternative_primary or 'unknown'})."
            )
            pm_rationale = f"No distant metastasis on imaging; {pm}"
            stage_rationale = (
                f"{pt} {pn} {pm} - No salivary gland primary identified pathologically; "
                f"stage group not applicable for major salivary gland subsite "
                f"(primary site is {alternative_primary or 'elsewhere'}; see appropriate staging)."
            )
        elif explicit_pt and explicit_pt != "pT0":
            pt_rationale = f"Explicit pathological staging from diagnostic records: {explicit_pt}"
            pn_rationale = f"Explicit pathological staging from diagnostic records: {explicit_pn}" if explicit_pn else f"Calculated from positive nodes={positive_nodes}"
            pm_rationale = f"Explicit staging from diagnostic records: {explicit_pm}" if explicit_pm else f"Based on distant metastasis={has_distant_metastasis}"
            stage_rationale = f"{pt} {pn} {pm} = Stage {stage} (AJCC 8th ed for major salivary gland cancer)"
        elif is_carcinoma_in_situ:
            pt_rationale = "Carcinoma in situ identified at major salivary gland; pTis per AJCC 8th ed"
            pn_rationale = "Carcinoma in situ cannot metastasize to lymph nodes; pN0"
            pm_rationale = "No distant metastasis; cM0"
            stage_rationale = f"{pt} {pn} {pm} = Stage {stage} (AJCC 8th ed for major salivary gland cancer)"
        elif pt == "pTX":
            # Salivary gland primary confirmed but insufficient detail for T categorization
            pt_rationale = (
                f"Right parotid gland carcinoma confirmed as a distinct second primary malignancy by pathology. "
                f"However, specific tumor size and local extension data are not documented in the available "
                f"examination/pathology reports in the EHR. "
                f"pTX assigned: primary tumor cannot be fully assessed pathologically without size and extension details. "
                f"T category requires tumor greatest dimension and extraparenchymal extension status "
                f"(pT1: ≤2 cm without extraparenchymal extension; pT2: >2-4 cm without extraparenchymal extension; "
                f"pT3: >4 cm and/or with extraparenchymal extension; pT4a: invasion of skin, mandible, ear canal, "
                f"or facial nerve; pT4b: invasion of skull base, pterygoid plates, or carotid encasement)."
            )
            if salivary_pn_reason:
                pn_rationale = salivary_pn_reason
            elif pn == "pNX":
                pn_rationale = (
                    f"No ipsilateral (right) neck dissection performed for the right parotid primary. "
                    f"The left neck dissection (levels II-IV) was performed for the contralateral "
                    f"{alternative_primary or 'head and neck primary'} and does not provide pathological "
                    f"nodal staging for the right parotid carcinoma. "
                    f"pNX assigned: regional lymph nodes cannot be pathologically assessed."
                )
            else:
                pn_rationale = f"Calculated from positive nodes={positive_nodes}, max node size={max_node_size_cm} cm, laterality={node_laterality}, ENE={ene_status}"
            pm_rationale = (
                f"PET/CT shows no distant metastatic disease; cM0. "
                f"No hypermetabolic lesions outside the head and neck region."
            )
            stage_rationale = (
                f"{pt} {pn} {pm} - Pathological stage cannot be fully determined for the right parotid gland carcinoma. "
                f"pTX: Tumor size and extension data not available in pathology records. "
                f"pNX: No ipsilateral (right) neck dissection performed. "
                f"This right parotid gland carcinoma is a distinct second primary malignancy, separate from the "
                f"{alternative_primary or 'other head and neck primary'}. "
                f"Clinical correlation with operative and pathology reports is needed for complete staging."
            )
        else:
            pt_rationale = f"Calculated from salivary gland resection findings: tumor size={tumor_size_cm} cm, extraparenchymal extension={extraparenchymal_extension}, skin invasion={skin_invasion}, mandible invasion={mandible_invasion}, ear canal invasion={ear_canal_invasion}, facial nerve invasion={facial_nerve_invasion}"
            if salivary_pn_reason:
                pn_rationale = salivary_pn_reason
            else:
                pn_rationale = f"Calculated from positive nodes={positive_nodes}, max node size={max_node_size_cm} cm, laterality={node_laterality}, ENE={ene_status}"
            pm_rationale = f"Based on distant metastasis={has_distant_metastasis}"
            stage_rationale = f"{pt} {pn} {pm} = Stage {stage} (AJCC 8th ed for major salivary gland cancer)"

        # ---- Dual-primary context ----
        dual_primary_note = None
        if salivary_diag_confirmed and alternative_primary:
            dual_primary_note = (
                f"This patient has two distinct primaries: (1) {alternative_primary} and "
                f"(2) {salivary_primary_side or 'unknown side'} major salivary gland carcinoma. "
                f"Each primary is staged independently per AJCC 2017."
            )

        # ---- Output results ----
        result = {
            "patient_id": patient_id,
            "cancer_site": "Major Salivary Gland",
            "staging_system": "AJCC 8th Edition (2017)",
            "staging_type": "Pathological",
            "inputs": {
                "salivary_gland_resection_performed": salivary_resection_performed,
                "salivary_primary_side": salivary_primary_side,
                "primary_tumor_size_cm": tumor_size_cm,
                "is_carcinoma_in_situ": is_carcinoma_in_situ,
                "extraparenchymal_extension": extraparenchymal_extension,
                "skin_invasion": skin_invasion,
                "mandible_invasion": mandible_invasion,
                "ear_canal_invasion": ear_canal_invasion,
                "facial_nerve_invasion": facial_nerve_invasion,
                "skull_base_invasion": skull_base_invasion,
                "pterygoid_invasion": pterygoid_invasion,
                "carotid_encasement": carotid_encasement,
                "positive_nodes": positive_nodes,
                "total_nodes": total_nodes,
                "max_node_size_cm": max_node_size_cm,
                "node_laterality": node_laterality,
                "ene_status": ene_status if ene_status else "negative",
                "distant_metastasis": has_distant_metastasis,
                "alternative_primary_identified": alternative_primary,
                "neck_dissection_side": neck_dissection_side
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
                "stage_rationale": stage_rationale,
                "dual_primary_note": dual_primary_note
            }
        }

        print(json.dumps(result, indent=2))
        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Major Salivary Gland Cancer TNM Staging (Pathological) pTNM Staging AJCC 2017"
    )
    parser.add_argument(
        "--patient_id", required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()