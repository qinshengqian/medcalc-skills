#!/usr/bin/env python3
"""
Laryngeal Cancer: Supraglottis (Clinical) cTNM Staging | AJCC 8th Edition (2017)

This script calculates clinical TNM staging for supraglottic laryngeal cancer
based on patient data retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Retrieve all relevant clinical data from EHR for staging."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports (CT, PET/CT, endoscopy)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY exam_time DESC
            """
        },
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        },
    )

    # Query admission record for H&P and clinical notes
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, initial_diagnosis, special_examination,
                   physical_examination, accessory_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY record_time DESC
            LIMIT 1
            """
        },
    )

    await manager.cleanup()

    # Helper to parse MCP result
    def parse_mcp_result(result):
        """Parse result from MCP executor, handling various formats."""
        if result is None:
            return []

        if isinstance(result, str):
            try:
                result = json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return []

        if isinstance(result, list):
            if len(result) > 0 and isinstance(result[0], dict):
                inner = result[0].get("result", result[0])
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    try:
                        parsed = json.loads(inner)
                        if isinstance(parsed, list):
                            return parsed
                        return [parsed]
                    except (json.JSONDecodeError, TypeError):
                        return [inner] if inner else []
            return result

        if isinstance(result, dict):
            inner = result.get("result", result)
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list):
                        return parsed
                    return [parsed]
                except (json.JSONDecodeError, TypeError):
                    return [inner] if inner else []

        return []

    # Parse results
    data = {
        "examinations": parse_mcp_result(exam_result),
        "diagnoses": parse_mcp_result(diag_result),
        "admission": parse_mcp_result(adm_result),
    }

    return data


def extract_clinical_findings(data: dict) -> dict:
    """Extract clinical findings relevant to supraglottic laryngeal cancer staging."""
    findings = {
        "supraglottic_tumor_visible": False,
        "supraglottic_subsites": [],  # e.g., aryepiglottic fold, false cord, epiglottis, ventricle
        "vocal_cord_mobility": "unknown",  # normal, impaired, fixed, unknown
        "glottic_involvement": False,
        "base_of_tongue_involvement": False,
        "vallecular_involvement": False,
        "pyriform_sinus_involvement": False,
        "postcricoid_involvement": False,
        "pre_epiglottic_invasion": False,
        "paraglottic_invasion": False,
        "thyroid_cartilage_erosion": False,
        "thyroid_cartilage_outer_cortex_invasion": False,
        "extralaryngeal_spread": False,
        "prevertebral_invasion": False,
        "carotid_encasement": False,
        "mediastinal_invasion": False,
        "ipsilateral_nodes": [],
        "contralateral_nodes": [],
        "bilateral_nodes": False,
        "max_node_size_cm": 0.0,
        "multiple_ipsilateral_nodes": False,
        "ene_positive": False,
        "distant_metastasis": False,
        "supraglottic_cis_detected": False,
        "examination_texts": [],
        "diagnosis_texts": [],
    }

    # Process examination reports
    exams = data.get("examinations", [])
    if isinstance(exams, str):
        try:
            exams = json.loads(exams)
        except json.JSONDecodeError:
            exams = []

    all_text = []
    for exam in exams:
        findings_text = exam.get("exam_findings", "") or ""
        conclusion = exam.get("exam_conclusion", "") or ""
        exam_type = exam.get("exam_type", "")
        combined = f"{findings_text} {conclusion}".lower()
        all_text.append(combined)

        # Check for supraglottic tumor visibility - handle negation
        if "supraglottic" in combined and ("lesion" in combined or "mass" in combined or
                                              "tumor" in combined or "thickening" in combined or
                                              "neoplasm" in combined):
            # Check for negation near the supraglottic keyword
            sup_idx = combined.find("supraglottic")
            is_negated = False
            while sup_idx != -1:
                window = combined[max(0, sup_idx - 40):sup_idx + 60]
                if any(neg in window for neg in ["no supraglottic", "no supraglottis",
                                                   "without supraglottic", "no supraglottic or",
                                                   "no supraglottic mass", "no supraglottic lesion",
                                                   "no supraglottic tumor"]):
                    is_negated = True
                    break
                sup_idx = combined.find("supraglottic", sup_idx + 1)
            if not is_negated:
                findings["supraglottic_tumor_visible"] = True

        # Identify supraglottic subsites involved
        subsite_keywords = {
            "aryepiglottic fold": ["aryepiglottic fold", "ae fold", "aryepiglottic"],
            "false vocal cord": ["false vocal cord", "false cord", "false vocal fold"],
            "epiglottis": ["epiglottis", "epiglottic"],
            "ventricle": ["ventricle", "ventricular"],
        }
        for subsite, keywords in subsite_keywords.items():
            for kw in keywords:
                if kw in combined:
                    if subsite not in findings["supraglottic_subsites"]:
                        findings["supraglottic_subsites"].append(subsite)
                    break

        # Check for vocal cord mobility
        if any(term in combined for term in ["vocal fold hypomobility", "vocal cord hypomobility",
                                               "impaired vocal cord", "impaired vocal fold",
                                               "impaired mobility"]):
            findings["vocal_cord_mobility"] = "impaired"
        if any(term in combined for term in ["vocal fold fixation", "vocal cord fixation",
                                               "fixed vocal cord", "fixed vocal fold",
                                               "cord fixation"]):
            findings["vocal_cord_mobility"] = "fixed"
        if any(term in combined for term in ["mobile", "normal mobility", "cords mobile",
                                               "cord mobility preserved", "vocal cords mobile"]):
            if findings["vocal_cord_mobility"] == "unknown":
                findings["vocal_cord_mobility"] = "normal"

        # Check for glottic involvement
        if "glottic" in combined and ("involvement" in combined or "extension" in combined or
                                        "invasion" in combined or "tumor" in combined):
            findings["glottic_involvement"] = True

        # Check for base of tongue involvement
        if "base of tongue" in combined and ("invasion" in combined or "involvement" in combined or
                                               "extension" in combined):
            findings["base_of_tongue_involvement"] = True

        # Check for vallecular involvement
        if "vallecul" in combined and ("invasion" in combined or "involvement" in combined or
                                        "extension" in combined):
            findings["vallecular_involvement"] = True

        # Check for pyriform sinus involvement
        if ("pyriform" in combined or "piriform" in combined) and \
           ("invasion" in combined or "involvement" in combined or "extension" in combined or
            "medial wall" in combined):
            findings["pyriform_sinus_involvement"] = True

        # Check for postcricoid involvement
        if "postcricoid" in combined and ("invasion" in combined or "involvement" in combined):
            findings["postcricoid_involvement"] = True

        # Check for pre-epiglottic space invasion
        if "pre-epiglottic" in combined and ("invasion" in combined or "involvement" in combined or
                                               "stranding" in combined or "tumor" in combined):
            findings["pre_epiglottic_invasion"] = True

        # Check for paraglottic invasion
        if "paraglottic" in combined and ("invasion" in combined or "stranding" in combined or
                                            "involvement" in combined or "tumor" in combined):
            findings["paraglottic_invasion"] = True

        # Check for no cartilage invasion (explicit negative) FIRST
        if "no cartilage invasion" in combined or "cartilages intact" in combined or \
           "no cartilage" in combined or "without cartilage" in combined or \
           "no osseous" in combined or "no destructive" in combined or \
           "no laryngeal cartilage" in combined or "no invasion" in combined:
            findings["thyroid_cartilage_erosion"] = False
            findings["thyroid_cartilage_outer_cortex_invasion"] = False
        elif "thyroid cartilage" in combined or "cartilage" in combined:
            # Only flag positive if NOT negated by context
            # Check for negation within a window around the keyword
            cartilage_keywords = ["destruction", "erosion", "invasion"]
            for kw in cartilage_keywords:
                idx = combined.find(kw)
                while idx != -1:
                    window = combined[max(0, idx-40):idx+len(kw)+10]
                    if not any(neg in window for neg in ["no ", "no ", "without ", "intact", "negative for"]):
                        if "outer cortex" in combined or "through" in combined or "breach" in combined:
                            findings["thyroid_cartilage_outer_cortex_invasion"] = True
                            findings["thyroid_cartilage_erosion"] = True
                        elif "inner cortex" in combined or "inner table" in combined:
                            findings["thyroid_cartilage_erosion"] = True
                        else:
                            findings["thyroid_cartilage_erosion"] = True
                        break
                    idx = combined.find(kw, idx + 1)

        # Check for extralaryngeal spread
        if any(term in combined for term in ["extralaryngeal", "beyond the larynx",
                                               "soft tissues of neck", "strap muscle",
                                               "thyroid invasion", "esophagus invasion",
                                               "trachea invasion"]):
            findings["extralaryngeal_spread"] = True

        # Check for very advanced features - must be in laryngeal context
        # Exclude findings clearly attributed to other primaries (parotid, thyroid, etc.)
        non_laryngeal_context = any(kw in combined for kw in [
            "parotid", "salivary gland", "thyroid mass", "thyroid carcinoma"
        ])
        laryngeal_context = any(kw in combined for kw in [
            "larynx", "laryngeal", "supraglottic", "supraglottis", "glottic",
            "vocal cord", "vocal fold", "epiglottis", "aryepiglottic"
        ])

        if "prevertebral" in combined and ("invasion" in combined or "involvement" in combined):
            if not non_laryngeal_context or laryngeal_context:
                findings["prevertebral_invasion"] = True
        if "carotid" in combined and ("encasement" in combined or "encased" in combined):
            # Only attribute carotid encasement to laryngeal primary if not clearly
            # from another primary site (parotid, etc.)
            if not non_laryngeal_context or laryngeal_context:
                findings["carotid_encasement"] = True
        if "mediastinal" in combined and ("invasion" in combined or "involvement" in combined):
            if not non_laryngeal_context or laryngeal_context:
                findings["mediastinal_invasion"] = True

        # Check for distant metastasis
        if exam_type in ["PET/CT", "PET-CT", "CT", "PET-CT", "FDG PET-CT"]:
            # Check for explicit negative first
            if "no distant" in combined or "no evidence of distant" in combined or \
               "no metastasis" in combined or "no metastatic" in combined or \
               "no other distant" in combined or "no additional distant" in combined:
                findings["distant_metastasis"] = False
            elif "distant metastasis" in combined or "metastatic disease" in combined:
                # Make sure it's not negated
                idx = combined.find("distant metastasis")
                if idx == -1:
                    idx = combined.find("metastatic disease")
                if idx != -1:
                    window = combined[max(0, idx-30):idx+30]
                    if not any(neg in window for neg in ["no ", "without ", "no evidence of"]):
                        findings["distant_metastasis"] = True
            # Handle 'distant hypermetabolic' - only positive if not preceded by 'no additional/no other'
            elif "distant hypermetabolic" in combined:
                idx = combined.find("distant hypermetabolic")
                window = combined[max(0, idx-30):idx+5]
                if not any(neg in window for neg in ["no additional", "no other", "no ", "without"]):
                    findings["distant_metastasis"] = True

        # Extract lymph node information
        # Look for node descriptions near level designations
        node_patterns = [
            r'(?:right|left|ipsilateral|contralateral)\s+level\s+(?:i{1,2}|iii|iv|v|vi)\s+(?:lymph\s+)?node\s*[~]?\s*(\d+\.?\d*)\s*cm',
            r'(\d+\.?\d*)\s*cm\s+(?:right|left)\s+level\s+(?:i{1,2}|iii|iv|v|vi)',
            r'level\s+(?:i{1,2}|iii|iv|v|vi)\s+(?:lymph\s+)?node\s*[~]?\s*(\d+\.?\d*)\s*cm',
        ]
        for pattern in node_patterns:
            size_matches = re.findall(pattern, combined)
            for size_str in size_matches:
                try:
                    size = float(size_str)
                    if size > 0:
                        findings["ipsilateral_nodes"].append(size)
                        findings["max_node_size_cm"] = max(findings["max_node_size_cm"], size)
                except ValueError:
                    pass

        # Broader node size extraction
        size_matches = re.findall(r'(\d+\.\d+)\s*cm', combined)
        context_keywords = ["node", "lymph", "adenopathy", "metastatic", "nodal"]
        exclude_keywords = ["parotid mass", "parotid lesion", "thyroid nodule", "thyroid mass",
                           "pulmonary nodule", "lung nodule", "liver lesion", "liver mass"]
        # Split into sentences using a regex that preserves decimal numbers
        sentences = re.split(r'(?<=[.!?])\s+(?=[a-z])', combined)
        for size_str in size_matches:
            try:
                size = float(size_str)
                if size > 0:
                    # Find the sentence containing this size
                    containing_sentence = ""
                    for sent in sentences:
                        if size_str + " cm" in sent or size_str + "cm" in sent:
                            containing_sentence = sent
                            break
                    # If no sentence found, use a wide window
                    if not containing_sentence:
                        idx = combined.find(size_str)
                        containing_sentence = combined[max(0, idx-100):idx+len(size_str)+100]
                    # Exclude sizes associated with non-nodal masses (within same sentence only)
                    if any(excl in containing_sentence for excl in exclude_keywords):
                        continue
                    # Check if any context keyword is in the same sentence
                    if any(kw in containing_sentence for kw in context_keywords):
                        if size not in findings["ipsilateral_nodes"]:
                            findings["ipsilateral_nodes"].append(size)
                            findings["max_node_size_cm"] = max(findings["max_node_size_cm"], size)
            except ValueError:
                pass

        # Check for multiple ipsilateral nodes
        if "multiple" in combined and ("nodes" in combined or "lymphadenopathy" in combined):
            findings["multiple_ipsilateral_nodes"] = True

        # Check for bilateral nodes - must be near 'nodes/lymphadenopathy' (not just co-occurring in text)
        if "bilateral" in combined and ("nodes" in combined or "lymphadenopathy" in combined):
            # Verify 'bilateral' actually modifies nodes, not something else (e.g., vocal cords)
            for pattern in ["bilateral lymphadenopathy", "bilateral nodes",
                           "bilateral lymph nodes", "bilateral nodal",
                           "bilateral cervical", "bilateral neck"]:
                if pattern in combined:
                    findings["bilateral_nodes"] = True
                    break
            # Also check proximity: 'bilateral' within 30 chars of 'nodes' or 'lymph'
            if not findings["bilateral_nodes"]:
                bi_idx = combined.find("bilateral")
                while bi_idx != -1:
                    window = combined[bi_idx:bi_idx + 40]
                    if any(kw in window for kw in ["nodes", "nodal", "lymphadenopathy", "lymph"]):
                        # Make sure it's not 'bilateral vocal cords mobile' or similar
                        if "vocal" not in window and "cord" not in window:
                            findings["bilateral_nodes"] = True
                            break
                    bi_idx = combined.find("bilateral", bi_idx + 1)

        # Check for contralateral nodes
        if "contralateral" in combined and ("node" in combined or "lymphadenopathy" in combined):
            findings["contralateral_nodes"].append(True)

        # Check for ENE - must handle negation
        ene_keywords = ["extranodal extension", "extracapsular extension", "extracapsular spread"]
        for ekw in ene_keywords:
            idx = combined.find(ekw)
            while idx != -1:
                window = combined[max(0, idx-30):idx+len(ekw)+5]
                if not any(neg in window for neg in ["without ", "no ", "no ", "negative for", "absent"]):
                    findings["ene_positive"] = True
                    break
                idx = combined.find(ekw, idx + 1)
        # Check for standalone ENE(+) notation
        if "ene(+" in combined or "ene positive" in combined or "ene present" in combined:
            findings["ene_positive"] = True
        # Explicitly check for ENE negative
        if "ene(-" in combined or "ene negative" in combined or "without extranodal" in combined or \
           "no extranodal" in combined or "no extracapsular" in combined or \
           "without extracapsular" in combined:
            findings["ene_positive"] = False

    # Explicitly check for no pathologic nodes (negative findings)
    for text in all_text:
        if "no pathologic" in text or "no suspicious" in text or \
           "no additional pathologic" in text or "no adenopathy" in text:
            if not findings["ipsilateral_nodes"]:
                findings["ipsilateral_nodes"] = []
                findings["max_node_size_cm"] = 0.0

    findings["examination_texts"] = all_text

    # Process diagnostic records
    diags = data.get("diagnoses", [])
    if isinstance(diags, str):
        try:
            diags = json.loads(diags)
        except json.JSONDecodeError:
            diags = []

    diag_texts = []
    for diag in diags:
        diag_name = diag.get("diagnosis_name", "") or ""
        diag_class = diag.get("diagnosis_class_name", "") or ""
        diag_source = diag.get("diagnosis_source", "") or ""
        diag_texts.append(diag_name.lower())

        # Check for supraglottic carcinoma in situ
        diag_lower = diag_name.lower()
        if ("supraglottic" in diag_lower or "supraglottis" in diag_lower or "larynx" in diag_lower or "laryngeal" in diag_lower):
            if "in situ" in diag_lower or "carcinoma in situ" in diag_lower or "cis" in diag_lower:
                findings["supraglottic_cis_detected"] = True
                findings["supraglottic_tumor_visible"] = True

    findings["diagnosis_texts"] = diag_texts

    # Process admission record
    adm = data.get("admission", [])
    if isinstance(adm, str):
        try:
            adm = json.loads(adm)
        except json.JSONDecodeError:
            adm = []

    for record in adm:
        doc_content = record.get("document_content", "") or ""
        special_exam = record.get("special_examination", "") or ""
        phys_exam = record.get("physical_examination", "") or ""
        accessory_exam = record.get("accessory_examination", "") or ""
        combined_adm = f"{doc_content} {special_exam} {phys_exam} {accessory_exam}".lower()

        # Reinforce vocal cord mobility assessment from H&P
        if any(term in combined_adm for term in ["vocal fold hypomobility", "vocal cord hypomobility"]):
            if findings["vocal_cord_mobility"] == "unknown":
                findings["vocal_cord_mobility"] = "impaired"
        if any(term in combined_adm for term in ["vocal fold fixation", "cord fixation", "fixed vocal"]):
            findings["vocal_cord_mobility"] = "fixed"
        if any(term in combined_adm for term in ["cords mobile", "vocal cords mobile", "cord mobility preserved"]):
            if findings["vocal_cord_mobility"] == "unknown":
                findings["vocal_cord_mobility"] = "normal"

        # Extract additional lymph node sizes from H&P
        size_matches = re.findall(r'(\d+\.?\d*)\s*cm', combined_adm)
        context_keywords = ["node", "lymph", "mass", "neck"]
        exclude_keywords = ["parotid mass", "parotid lesion", "thyroid nodule", "thyroid mass",
                           "pulmonary nodule", "lung nodule", "liver lesion", "liver mass"]
        # Split into sentences using regex that preserves decimal numbers
        sentences_adm = re.split(r'(?<=[.!?])\s+(?=[a-z])', combined_adm)
        for size_str in size_matches:
            try:
                size = float(size_str)
                if size > 0 and size not in findings["ipsilateral_nodes"]:
                    # Find the sentence containing this size
                    containing_sentence = ""
                    for sent in sentences_adm:
                        if size_str + " cm" in sent or size_str + "cm" in sent:
                            containing_sentence = sent
                            break
                    if not containing_sentence:
                        idx = combined_adm.find(size_str)
                        containing_sentence = combined_adm[max(0, idx-100):idx+len(size_str)+100]
                    # Exclude sizes associated with non-nodal masses
                    if any(excl in containing_sentence for excl in exclude_keywords):
                        continue
                    if any(kw in containing_sentence for kw in context_keywords):
                        findings["ipsilateral_nodes"].append(size)
                        findings["max_node_size_cm"] = max(findings["max_node_size_cm"], size)
            except ValueError:
                pass

        # Check for bilateral nodes in admission text - must be near 'nodes/lymphadenopathy'
        if "bilateral" in combined_adm and ("nodes" in combined_adm or "lymphadenopathy" in combined_adm):
            for pattern in ["bilateral lymphadenopathy", "bilateral nodes",
                           "bilateral lymph nodes", "bilateral nodal",
                           "bilateral cervical", "bilateral neck"]:
                if pattern in combined_adm:
                    findings["bilateral_nodes"] = True
                    break
            if not findings["bilateral_nodes"]:
                bi_idx = combined_adm.find("bilateral")
                while bi_idx != -1:
                    window = combined_adm[bi_idx:bi_idx + 40]
                    if any(kw in window for kw in ["nodes", "nodal", "lymphadenopathy", "lymph"]):
                        if "vocal" not in window and "cord" not in window:
                            findings["bilateral_nodes"] = True
                            break
                    bi_idx = combined_adm.find("bilateral", bi_idx + 1)

    return findings


def determine_ct(findings: dict) -> tuple:
    """
    Determine clinical T category for supraglottic laryngeal cancer.
    Returns (cT_category, reasoning).

    AJCC 8th Edition Supraglottis T criteria:
    - TX: Primary tumor cannot be assessed
    - T0: No evidence of primary tumor
    - Tis: Carcinoma in situ
    - T1: Limited to one subsite of supraglottis, normal vocal cord mobility
    - T2: Invades more than one adjacent subsite of supraglottis or glottis or
          region outside supraglottis (e.g., base of tongue, vallecula, medial wall
          pyriform sinus), without fixation of the larynx
    - T3: Limited to larynx with vocal cord fixation and/or invades postcricoid area,
          pre-epiglottic space, paraglottic space, and/or inner cortex of thyroid cartilage
    - T4a: Invades through outer cortex of thyroid cartilage and/or extralaryngeal spread
    - T4b: Prevertebral invasion, carotid encasement, mediastinal invasion
    """
    reasons = []

    # Check for carcinoma in situ first - takes priority
    if findings["supraglottic_cis_detected"]:
        reasons.append("Supraglottic carcinoma in situ identified on pathology/endoscopy")
        return "cTis", "; ".join(reasons)

    # Check for very advanced disease first (T4b)
    if findings["prevertebral_invasion"]:
        reasons.append("Prevertebral space invasion detected")
        return "cT4b", "; ".join(reasons)
    if findings["carotid_encasement"]:
        reasons.append("Carotid artery encasement detected")
        return "cT4b", "; ".join(reasons)
    if findings["mediastinal_invasion"]:
        reasons.append("Mediastinal structure invasion detected")
        return "cT4b", "; ".join(reasons)

    # Check for moderately advanced disease (T4a)
    if findings["thyroid_cartilage_outer_cortex_invasion"] or findings["extralaryngeal_spread"]:
        if findings["thyroid_cartilage_outer_cortex_invasion"]:
            reasons.append("Invasion through outer cortex of thyroid cartilage")
        if findings["extralaryngeal_spread"]:
            reasons.append("Extralaryngeal spread detected")
        return "cT4a", "; ".join(reasons)

    # Check for T3: vocal cord fixation OR invasion of postcricoid/pre-epiglottic/
    # paraglottic space OR inner cortex thyroid cartilage
    t3_features = []
    if findings["vocal_cord_mobility"] == "fixed":
        t3_features.append("Vocal cord fixation")
    if findings["postcricoid_involvement"]:
        t3_features.append("Postcricoid area invasion")
    if findings["pre_epiglottic_invasion"]:
        t3_features.append("Pre-epiglottic space invasion")
    if findings["paraglottic_invasion"]:
        t3_features.append("Paraglottic space invasion")
    if findings["thyroid_cartilage_erosion"] and not findings["thyroid_cartilage_outer_cortex_invasion"]:
        t3_features.append("Inner cortex thyroid cartilage involvement")

    if t3_features and findings["supraglottic_tumor_visible"]:
        return "cT3", "; ".join(t3_features)

    # Check for T2: involves more than one subsite or extends outside supraglottis
    # without fixation
    num_subsites = len(findings["supraglottic_subsites"])
    t2_extension = []

    if num_subsites > 1:
        t2_extension.append(f"Tumor involves multiple supraglottic subsites ({', '.join(findings['supraglottic_subsites'])})")
    if findings["glottic_involvement"]:
        t2_extension.append("Extension to glottis")
    if findings["base_of_tongue_involvement"]:
        t2_extension.append("Extension to base of tongue")
    if findings["vallecular_involvement"]:
        t2_extension.append("Extension to vallecula")
    if findings["pyriform_sinus_involvement"]:
        t2_extension.append("Extension to medial wall of pyriform sinus")
    if findings["vocal_cord_mobility"] == "impaired":
        t2_extension.append("Impaired vocal cord mobility")

    if t2_extension and findings["supraglottic_tumor_visible"]:
        # Ensure no fixation (which would be T3)
        if findings["vocal_cord_mobility"] != "fixed":
            return "cT2", "; ".join(t2_extension)

    # Check for T1: limited to one subsite, normal mobility
    if findings["supraglottic_tumor_visible"] and num_subsites <= 1:
        if findings["vocal_cord_mobility"] in ["normal", "unknown"]:
            if not t2_extension:
                subsite_str = findings["supraglottic_subsites"][0] if findings["supraglottic_subsites"] else "supraglottis"
                reasons.append(f"Tumor limited to one subsite of supraglottis ({subsite_str}) with normal vocal cord mobility")
                return "cT1", "; ".join(reasons)

    # If tumor is visible but we can't determine exact extent
    if findings["supraglottic_tumor_visible"]:
        # Default based on what we know
        if findings["vocal_cord_mobility"] == "fixed":
            return "cT3", "Vocal cord fixation with supraglottic tumor"
        if t2_extension:
            return "cT2", "; ".join(t2_extension)
        reasons.append("Supraglottic tumor identified; extent cannot be fully determined")
        return "cTX", "; ".join(reasons)

    # No supraglottic tumor identified
    reasons.append("No evidence of primary supraglottic tumor")
    return "cT0", "; ".join(reasons)


def determine_cn(findings: dict) -> tuple:
    """
    Determine clinical N category for laryngeal cancer.
    Returns (cN_category, reasoning).

    AJCC 8th Edition N criteria (same for all head and neck sites except thyroid and nasopharynx):
    - NX: Cannot be assessed
    - N0: No regional lymph node metastasis
    - N1: Single ipsilateral node ≤3 cm, ENE(−)
    - N2a: Single ipsilateral node >3–6 cm ENE(−) OR single ipsilateral ≤3 cm ENE(+)
    - N2b: Multiple ipsilateral nodes ≤6 cm ENE(−)
    - N2c: Bilateral/contralateral nodes ≤6 cm ENE(−)
    - N3a: Node >6 cm ENE(−)
    - N3b: Any node with clinically overt ENE(+)
    """
    reasons = []

    # Carcinoma in situ cannot metastasize - override any node findings
    if findings.get("supraglottic_cis_detected"):
        reasons.append("Carcinoma in situ cannot produce nodal metastasis; any nodes are attributed to other primaries")
        return "cN0", "; ".join(reasons)

    ipsi_nodes = findings["ipsilateral_nodes"]
    max_size = findings["max_node_size_cm"]
    bilateral = findings["bilateral_nodes"]
    ene = findings["ene_positive"]
    contralateral = findings["contralateral_nodes"]

    # Check if no nodes were found at all
    if not ipsi_nodes and max_size == 0 and not bilateral:
        # Check exam text for explicit statement about nodes
        has_negative_nodes = False
        for text in findings.get("examination_texts", []):
            if "no pathologic" in text or "no suspicious" in text or \
               "no adenopathy" in text or "no additional" in text:
                has_negative_nodes = True
                break
        if has_negative_nodes:
            return "cN0", "No regional lymph node metastasis identified"
        # Check if any imaging of the neck was done
        has_neck_imaging = False
        for text in findings.get("examination_texts", []):
            if "node" in text or "lymph" in text:
                has_neck_imaging = True
                break
        if not has_neck_imaging:
            return "cNX", "Regional lymph nodes cannot be assessed from available data"
        return "cN0", "No regional lymph node metastasis identified on imaging"

    # Check for ENE first
    if ene:
        if len(ipsi_nodes) <= 1 and max_size <= 3:
            reasons.append(f"Single ipsilateral node {max_size} cm with clinically overt ENE")
            return "cN2a", "; ".join(reasons)
        reasons.append("Clinically overt extranodal extension with node(s)")
        return "cN3b", "; ".join(reasons)

    # N3a: any node >6 cm
    if max_size > 6:
        reasons.append(f"Lymph node >6 cm ({max_size} cm), ENE negative")
        return "cN3a", "; ".join(reasons)

    # N2c: bilateral/contralateral nodes ≤6 cm
    if bilateral and max_size <= 6:
        reasons.append(f"Bilateral/contralateral lymph nodes ≤6 cm (max {max_size} cm)")
        return "cN2c", "; ".join(reasons)

    if contralateral and max_size <= 6:
        reasons.append(f"Contralateral lymph nodes ≤6 cm (max {max_size} cm)")
        return "cN2c", "; ".join(reasons)

    # N2b: multiple ipsilateral nodes ≤6 cm
    if (len(ipsi_nodes) > 1 or findings["multiple_ipsilateral_nodes"]) and max_size <= 6:
        reasons.append(f"Multiple ipsilateral lymph nodes ≤6 cm (max {max_size} cm, {len(ipsi_nodes)} nodes)")
        return "cN2b", "; ".join(reasons)

    # N2a: single ipsilateral node >3–6 cm
    if len(ipsi_nodes) == 1 and 3 < max_size <= 6:
        reasons.append(f"Single ipsilateral node >3 cm and ≤6 cm ({max_size} cm), ENE negative")
        return "cN2a", "; ".join(reasons)

    # N1: single ipsilateral node ≤3 cm
    if len(ipsi_nodes) >= 1 and max_size <= 3:
        reasons.append(f"Single ipsilateral node ≤3 cm ({max_size} cm), ENE negative")
        return "cN1", "; ".join(reasons)

    return "cN0", "No regional lymph node metastasis identified"


def determine_cm(findings: dict) -> tuple:
    """
    Determine clinical M category.
    Returns (cM_category, reasoning).
    """
    if findings["distant_metastasis"]:
        return "cM1", "Distant metastasis identified on imaging"
    return "cM0", "No evidence of distant metastasis"


def determine_stage(ct: str, cn: str, cm: str) -> tuple:
    """
    Determine overall clinical stage group based on cT, cN, cM.
    Returns (stage, reasoning).
    """
    if cm == "cM1":
        return "Stage IVC", "Distant metastasis present"

    # Extract numeric T
    t_val = 0
    if ct.startswith("cT"):
        try:
            t_str = ct[2:].rstrip("ab").rstrip("X")
            if t_str:
                t_val = int(t_str)
        except ValueError:
            pass

    # Extract numeric N
    n_val = 0
    n_sub = ""
    if cn.startswith("cN"):
        n_str = cn[2:]
        if n_str and n_str[0].isdigit():
            n_val = int(n_str[0])
            if len(n_str) > 1:
                n_sub = n_str[1:]

    # Stage IVB
    if ct in ["cT4b"] or cn in ["cN3a", "cN3b"]:
        return "Stage IVB", f"Very advanced local disease or N3 nodal disease ({ct}, {cn})"

    # Stage IVA
    if ct == "cT4a" and cn in ["cN0", "cN1"]:
        return "Stage IVA", "Moderately advanced local disease"
    if t_val <= 4 and cn in ["cN2a", "cN2b", "cN2c"]:
        return "Stage IVA", f"N2 nodal disease ({cn})"
    if ct == "cT4a":
        return "Stage IVA", "Moderately advanced local disease"

    # Stage III
    if ct == "cT3" and cn == "cN0":
        return "Stage III", "T3 tumor with no nodal disease"
    if t_val in [1, 2, 3] and cn == "cN1":
        return "Stage III", f"T{t_val} tumor with N1 nodal disease"

    # Stage II
    if ct == "cT2" and cn == "cN0":
        return "Stage II", "T2 tumor with no nodal disease"

    # Stage I
    if ct == "cT1" and cn == "cN0":
        return "Stage I", "T1 tumor with no nodal disease"

    # Stage 0
    if ct in ["cT0", "cTis"] and cn == "cN0":
        return "Stage 0", "No invasive tumor or carcinoma in situ"

    if ct == "cT0":
        return "Stage 0", "No evidence of primary supraglottic tumor"

    return "Cannot be determined", f"Insufficient data for stage assignment ({ct}, {cn}, {cm})"


async def main(patient_id: str):
    """Main function to calculate clinical TNM staging for supraglottic laryngeal cancer."""
    print("=" * 70)
    print("Laryngeal Cancer: Supraglottis (Clinical) cTNM Staging | AJCC 8th Edition")
    print("=" * 70)
    print(f"Patient ID: {patient_id}")
    print()

    # Step 1: Query patient data
    data = await query_patient_data(patient_id)

    # Step 2: Extract clinical findings
    findings = extract_clinical_findings(data)

    print("CLINICAL FINDINGS RELEVANT TO SUPRAGLOTTIC STAGING:")
    print("-" * 50)
    print(f"  Supraglottic tumor visible: {findings['supraglottic_tumor_visible']}")
    print(f"  Supraglottic subsites involved: {findings['supraglottic_subsites']}")
    print(f"  Vocal cord mobility: {findings['vocal_cord_mobility']}")
    print(f"  Glottic involvement: {findings['glottic_involvement']}")
    print(f"  Base of tongue involvement: {findings['base_of_tongue_involvement']}")
    print(f"  Vallecular involvement: {findings['vallecular_involvement']}")
    print(f"  Pyriform sinus involvement: {findings['pyriform_sinus_involvement']}")
    print(f"  Postcricoid involvement: {findings['postcricoid_involvement']}")
    print(f"  Pre-epiglottic space invasion: {findings['pre_epiglottic_invasion']}")
    print(f"  Paraglottic space invasion: {findings['paraglottic_invasion']}")
    print(f"  Thyroid cartilage erosion: {findings['thyroid_cartilage_erosion']}")
    print(f"  Outer cortex invasion: {findings['thyroid_cartilage_outer_cortex_invasion']}")
    print(f"  Extralaryngeal spread: {findings['extralaryngeal_spread']}")
    print(f"  Ipsilateral nodes: {findings['ipsilateral_nodes']}")
    print(f"  Max node size (cm): {findings['max_node_size_cm']}")
    print(f"  Multiple ipsilateral nodes: {findings['multiple_ipsilateral_nodes']}")
    print(f"  Bilateral nodes: {findings['bilateral_nodes']}")
    print(f"  ENE positive: {findings['ene_positive']}")
    print(f"  Distant metastasis: {findings['distant_metastasis']}")
    print()

    # Step 3: Determine cT
    ct, ct_reason = determine_ct(findings)
    print(f"CLINICAL T CATEGORY: {ct}")
    print(f"  Reasoning: {ct_reason}")
    print()

    # Step 4: Determine cN
    cn, cn_reason = determine_cn(findings)
    print(f"CLINICAL N CATEGORY: {cn}")
    print(f"  Reasoning: {cn_reason}")
    print()

    # Step 5: Determine cM
    cm, cm_reason = determine_cm(findings)
    print(f"CLINICAL M CATEGORY: {cm}")
    print(f"  Reasoning: {cm_reason}")
    print()

    # Step 6: Determine overall stage
    stage, stage_reason = determine_stage(ct, cn, cm)
    print(f"CLINICAL STAGE: {stage}")
    print(f"  Reasoning: {stage_reason}")
    print()

    print("=" * 70)
    print(f"FINAL RESULT: {ct} {cn} {cm} | {stage}")
    print("=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Laryngeal Cancer: Supraglottis (Clinical) cTNM Staging | AJCC 8th Edition"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
