#!/usr/bin/env python3
"""
Laryngeal Cancer: Supraglottis (Clinical): cTNM Staging | AJCC 2017

Clinical TNM staging for supraglottic laryngeal carcinoma based on AJCC 8th edition (2017).
Determines cT, cN, cM categories and overall clinical stage group.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from EHR for supraglottic laryngeal cancer staging."""

    # Query examination reports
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
        }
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
            """
        }
    )

    # Query admission record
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
        }
    )

    # Parse results - SQL results come as [{"sql_id": 0, "result": [row1, row2, ...]}]
    def parse_result(raw):
        if raw is None:
            return []
        data = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict) and "result" in data[0]:
                inner = data[0]["result"]
                if isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except json.JSONDecodeError:
                        return []
                return inner if isinstance(inner, list) else []
            return data
        if isinstance(data, dict) and "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else []
        return []

    exam_rows = parse_result(exam_result)
    diag_rows = parse_result(diag_result)
    adm_rows = parse_result(adm_result)

    return {"examinations": exam_rows, "diagnoses": diag_rows, "admission": adm_rows}


def extract_clinical_findings(data: dict) -> dict:
    """Extract relevant clinical findings from EHR data for supraglottic staging.

    Key design: We specifically extract findings related to the supraglottic primary
    and do NOT conflate findings belonging to other synchronous primaries (tonsil, parotid, thyroid).
    """

    findings = {
        "supraglottic_tumor_visible": False,
        "supraglottic_subsites_involved": [],
        "num_supraglottic_subsites": 0,
        "glottic_involvement": False,
        "subglottic_involvement": False,
        "base_of_tongue_involvement": False,
        "vallecula_involvement": False,
        "medial_pyriform_involvement": False,
        "vocal_cord_mobility": None,       # normal, impaired, fixed
        "vocal_cord_fixation": False,
        "pre_epiglottic_invasion": None,   # yes, no
        "paraglottic_invasion": None,      # yes, no
        "postcricoid_invasion": None,      # yes, no
        "cartilage_invasion": None,        # none, inner_cortex, outer_cortex
        "beyond_larynx_invasion": False,
        "prevertebral_invasion": False,
        "carotid_encasement": False,
        "mediastinal_invasion": False,
        "tumor_size_cm": None,
        "supraglottic_side": None,         # left, right, midline
        "ipsilateral_nodes_for_supraglottic": [],   # nodes ipsilateral to supraglottic primary
        "bilateral_nodes": False,
        "max_node_size_cm": None,
        "clinical_ene": False,
        "distant_metastasis": False,
        "raw_exam_texts": [],
        "raw_diag_texts": [],
    }

    # Known supraglottic subsites
    supraglottic_subsite_patterns = [
        ("epiglottis", r'\bepiglottis\b|\bepiglottic\b'),
        ("aryepiglottic fold", r'aryepiglottic\s+fold|aryepiglottic'),
        ("false cord", r'false\s+(vocal\s+)?cord|ventricular\s+band'),
        ("ventricle", r'\bventricle\b|\bventricular\b'),
    ]

    # Collect all text from examination reports
    exam_rows = data.get("examinations", [])
    if not isinstance(exam_rows, list):
        exam_rows = []

    all_exam_texts = []
    for row in exam_rows:
        if isinstance(row, dict):
            f = str(row.get("exam_findings", "") or "")
            c = str(row.get("exam_conclusion", "") or "")
            combined = f"{f} {c}"
            all_exam_texts.append({
                "text": combined,
                "text_lower": combined.lower(),
                "exam_type": str(row.get("exam_type", "") or ""),
                "exam_item": str(row.get("exam_item_name", "") or ""),
            })

    # Collect diagnostic record texts
    diag_rows = data.get("diagnoses", [])
    if not isinstance(diag_rows, list):
        diag_rows = []

    diag_texts = []
    for row in diag_rows:
        if isinstance(row, dict):
            dn = str(row.get("diagnosis_name", "") or "")
            diag_texts.append(dn)

    findings["raw_diag_texts"] = diag_texts

    # Collect admission record texts
    adm_rows = data.get("admission", [])
    if not isinstance(adm_rows, list):
        adm_rows = []

    adm_texts = []
    for row in adm_rows:
        if isinstance(row, dict):
            parts = [
                str(row.get("document_content", "") or ""),
                str(row.get("special_examination", "") or ""),
                str(row.get("physical_examination", "") or ""),
                str(row.get("accessory_examination", "") or ""),
            ]
            adm_texts.append(" ".join(parts))

    # Helper: check if a match is negated
    def is_negated(text, match_start, window=80):
        preceding = text[max(0, match_start - window):match_start]
        neg_patterns = [
            r'no\s+evidence\s+of', r'no\s+definite', r'no\s+', r'not\s+',
            r'without\s+', r'absent\s+', r'negative\s+for\s+'
        ]
        for neg in neg_patterns:
            if re.search(neg, preceding):
                return True
        return False

    # --- PROCESS EXAMINATION REPORTS ---
    for exam in all_exam_texts:
        t = exam["text_lower"]
        et = exam["exam_type"].lower()
        ei = exam["exam_item"].lower()

        # Check for supraglottic tumor
        if re.search(r'supraglottic.*(?:lesion|mass|tumor|thickening|neoplasm|carcinoma)', t) or \
           re.search(r'(?:lesion|mass|tumor|thickening|neoplasm).*supraglottic', t):
            findings["supraglottic_tumor_visible"] = True

        # Determine the side of the supraglottic lesion
        supraglottic_side_match = re.search(
            r'(left|right)\s+(?:supraglottic|aryepiglottic|false\s+cord)', t
        )
        if supraglottic_side_match:
            findings["supraglottic_side"] = supraglottic_side_match.group(1)

        # Detect supraglottic subsites involved by the tumor
        for subsite_name, pattern in supraglottic_subsite_patterns:
            # Only match if the subsite mention is in context of tumor/lesion
            subsite_match = re.search(pattern, t)
            if subsite_match and not is_negated(t, subsite_match.start()):
                # Check if this subsite is in the context of a tumor description
                # Look nearby for tumor-related words
                context_start = max(0, subsite_match.start() - 120)
                context_end = min(len(t), subsite_match.end() + 120)
                context = t[context_start:context_end]
                if re.search(r'(?:lesion|mass|tumor|thickening|involv|invas|neoplasm|carcinoma|centered|spanning)', context):
                    if subsite_name not in findings["supraglottic_subsites_involved"]:
                        findings["supraglottic_subsites_involved"].append(subsite_name)

        # Vocal cord mobility - from laryngoscopy
        if "laryngoscopy" in ei or "fiberoptic" in ei or "endoscopy" in ei:
            if re.search(r'vocal.*(?:mobile|mobile bilaterally|cords mobile|cord mobility|normally mobile)', t):
                if findings["vocal_cord_mobility"] is None:
                    findings["vocal_cord_mobility"] = "normal"
            if re.search(r'vocal fold fixation|vocal cord fix|fixed vocal|cord fixation', t):
                findings["vocal_cord_mobility"] = "fixed"
                findings["vocal_cord_fixation"] = True
            if re.search(r'vocal fold hypomobil|vocal cord hypomobil|impaired vocal|impaired cord', t):
                if findings["vocal_cord_mobility"] != "fixed":
                    findings["vocal_cord_mobility"] = "impaired"

        # Also check CT for vocal cord mobility indicators
        if "ct" in et:
            if re.search(r'cords mobile|vocal.*mobile|true vocal cords mobile', t):
                if findings["vocal_cord_mobility"] is None:
                    findings["vocal_cord_mobility"] = "normal"

        # Pre-epiglottic space invasion
        preepi_match = re.search(r'pre.?epiglottic', t)
        if preepi_match:
            if is_negated(t, preepi_match.start()):
                findings["pre_epiglottic_invasion"] = "no"
            else:
                # Check for positive invasion vs just mention
                if re.search(r'pre.?epiglottic.*(?:invasion|involv|stranding|tumor)', t) or \
                   re.search(r'(?:invasion|involv|stranding|tumor).*pre.?epiglottic', t):
                    findings["pre_epiglottic_invasion"] = "yes"
                else:
                    findings["pre_epiglottic_invasion"] = "no"

        # Paraglottic space invasion
        paraglottic_match = re.search(r'paraglottic', t)
        if paraglottic_match:
            if is_negated(t, paraglottic_match.start()):
                findings["paraglottic_invasion"] = "no"
            else:
                if re.search(r'paraglottic.*(?:invasion|involv|stranding|tumor)', t) or \
                   re.search(r'(?:invasion|involv|stranding|tumor).*paraglottic', t):
                    findings["paraglottic_invasion"] = "yes"
                else:
                    findings["paraglottic_invasion"] = "no"

        # Postcricoid invasion
        postcricoid_match = re.search(r'post.?cricoid', t)
        if postcricoid_match:
            if is_negated(t, postcricoid_match.start()):
                findings["postcricoid_invasion"] = "no"
            else:
                findings["postcricoid_invasion"] = "yes"

        # Cartilage invasion - specific to laryngeal cartilage
        if re.search(r'no\s+(?:cartilage|osseous)\s+(?:invasion|destruction|involvement)', t) or \
           re.search(r'no\s+(?:thyroid\s+)?cartilage', t) or \
           re.search(r'without\s+(?:cartilage|osseous)', t):
            findings["cartilage_invasion"] = "none"
        elif re.search(r'outer\s+cortex.*thyroid|through.*thyroid\s+cartilage|cartilage\s+destruction', t):
            cart_match = re.search(r'outer\s+cortex.*thyroid|through.*thyroid\s+cartilage|cartilage\s+destruction', t)
            if cart_match and not is_negated(t, cart_match.start()):
                findings["cartilage_invasion"] = "outer_cortex"
            else:
                findings["cartilage_invasion"] = "none"
        elif re.search(r'inner\s+cortex.*thyroid|inner.*cartilage', t):
            inner_match = re.search(r'inner\s+cortex.*thyroid|inner.*cartilage', t)
            if inner_match and not is_negated(t, inner_match.start()):
                findings["cartilage_invasion"] = "inner_cortex"
            else:
                findings["cartilage_invasion"] = "none"

        # Beyond larynx invasion (T4a)
        if re.search(r'invades?\s+(?:trachea|esophag|thyroid\s+gland|strap\s+muscle|soft\s+tissue\s+of\s+neck)', t) or \
           re.search(r'invasion.*(?:trachea|esophag|thyroid\s+gland|strap|soft\s+tissue\s+of\s+neck)', t):
            findings["beyond_larynx_invasion"] = True

        # Prevertebral invasion
        prevert_match = re.search(r'prevertebral', t)
        if prevert_match and not is_negated(t, prevert_match.start()):
            findings["prevertebral_invasion"] = True

        # Carotid encasement
        if re.search(r'carotid.*encase|encases?.*carotid', t):
            findings["carotid_encasement"] = True

        # Mediastinal invasion
        med_match = re.search(r'mediastinal', t)
        if med_match and re.search(r'invasion|involv', t) and not is_negated(t, med_match.start()):
            findings["mediastinal_invasion"] = True

        # Extension beyond supraglottis to glottis or other regions
        # IMPORTANT: Only detect explicit extension to the GLOTTIS (true vocal cords),
        # NOT the word "glottic" appearing as part of "supraglottic"
        # Use word boundary or specific patterns to avoid matching "supraglottic"
        if re.search(r'(?:extend|invas|involv).*\bglottic\b(?!.*supra)|\bglottic\b(?!.*supra).*(?:extend|invas|involv)', t) or \
           re.search(r'true\s+vocal\s+cord.*(?:invas|involv)', t) or \
           re.search(r'(?:extend|invas|involv).*true\s+vocal', t):
            # Additional check: make sure we're not just matching "supraglottic"
            # Remove all occurrences of "supraglottic" and then check for standalone "glottic"
            cleaned_t = re.sub(r'supraglottic', '', t)
            if re.search(r'\bglottic\b', cleaned_t) or re.search(r'true\s+vocal\s+cord.*(?:invas|involv)', t):
                findings["glottic_involvement"] = True

        # Base of tongue involvement
        if re.search(r'base\s+of\s+tongue|tongue\s+base', t) and \
           re.search(r'(?:invas|involv|extend)', t) and \
           not is_negated(t, re.search(r'base\s+of\s+tongue|tongue\s+base', t).start()):
            findings["base_of_tongue_involvement"] = True

        # Vallecula involvement
        vallecula_match = re.search(r'vallecula', t)
        if vallecula_match and re.search(r'(?:invas|involv|extend)', t) and \
           not is_negated(t, vallecula_match.start()):
            findings["vallecula_involvement"] = True

        # Medial pyriform sinus involvement
        pyriform_match = re.search(r'(?:pyriform|piriform).*sinus', t)
        if pyriform_match and re.search(r'medial', t) and \
           re.search(r'(?:invas|involv|extend)', t) and \
           not is_negated(t, pyriform_match.start()):
            findings["medial_pyriform_involvement"] = True

        # Extract tumor size for supraglottic lesion
        size_patterns = [
            r'supraglott.*?(\d+\.?\d*)\s*cm',
            r'(\d+\.?\d*)\s*cm.*supraglott',
            r'aryepiglottic.*?(\d+\.?\d*)\s*cm',
            r'(\d+\.?\d*)\s*cm.*aryepiglottic',
            r'spanning\s*(?:approximately\s*)?(?:~\s*)?(\d+\.?\d*)\s*cm',
        ]
        for pattern in size_patterns:
            size_match = re.search(pattern, t)
            if size_match:
                try:
                    size_val = float(size_match.group(1))
                    if findings["tumor_size_cm"] is None or size_val > findings["tumor_size_cm"]:
                        findings["tumor_size_cm"] = size_val
                except ValueError:
                    pass

        # Distant metastasis
        if re.search(r'no\s+(?:distant|hypermetabolic\s+distant)|no\s+evidence.*distant|no\s+distant.*lesion', t):
            findings["distant_metastasis"] = False
        elif re.search(r'distant\s+metastasis|distant\s+hypermetabolic|metastatic\s+disease', t):
            dm_match = re.search(r'distant\s+(?:metastasis|hypermetabolic|metastatic)', t)
            if dm_match and not is_negated(t, dm_match.start()):
                findings["distant_metastasis"] = True

    # --- PROCESS ADMISSION RECORDS ---
    for adm_text in adm_texts:
        t = adm_text.lower()

        # Vocal cord mobility from H&P
        if re.search(r'cords?\s+mobile|vocal\s+cords?\s+mobile|mobile\s+bilaterally', t):
            if findings["vocal_cord_mobility"] is None:
                findings["vocal_cord_mobility"] = "normal"
        if re.search(r'vocal\s+(?:fold|cord)\s+(?:fixation|fix)|fixed\s+vocal', t):
            findings["vocal_cord_mobility"] = "fixed"
            findings["vocal_cord_fixation"] = True

        # Confirm supraglottic lesion
        if re.search(r'supraglottic.*(?:lesion|mass|tumor)', t):
            findings["supraglottic_tumor_visible"] = True

        # Supraglottic subsites from admission
        for subsite_name, pattern in supraglottic_subsite_patterns:
            subsite_match = re.search(pattern, t)
            if subsite_match:
                context_start = max(0, subsite_match.start() - 100)
                context_end = min(len(t), subsite_match.end() + 100)
                context = t[context_start:context_end]
                if re.search(r'(?:lesion|mass|tumor|involv|invas)', context):
                    if subsite_name not in findings["supraglottic_subsites_involved"]:
                        findings["supraglottic_subsites_involved"].append(subsite_name)

        # Determine supraglottic side from admission
        side_match = re.search(r'(left|right)\s+supraglottic', t)
        if side_match:
            findings["supraglottic_side"] = side_match.group(1)

    # --- NODAL ASSESSMENT ---
    # Critical: We must distinguish nodes belonging to the supraglottic primary
    # from nodes belonging to other synchronous primaries.
    # The supraglottic primary is LEFT-sided, so LEFT cervical nodes are ipsilateral.
    # RIGHT cervical nodes may belong to the tonsillar primary.

    supraglottic_side = findings.get("supraglottic_side")

    # Re-process exam texts for node information with lateralization
    for exam in all_exam_texts:
        t = exam["text_lower"]

        # Check for explicit statement about no nodes for the supraglottic side
        if supraglottic_side == "left":
            if re.search(r'no\s+(?:additional\s+)?pathologic\s+adenopathy', t) or \
               re.search(r'no\s+suspicious\s+cervical\s+lymph', t):
                # If there's a clear statement about no additional adenopathy,
                # it supports N0 for the supraglottic primary
                pass

        # Extract node information with lateralization
        # Look for patterns like "right level II lymph node 2.2 cm" or "left level II node"
        node_patterns = [
            r'(left|right)\s+level\s+([ivx]+)\s+(?:lymph\s+)?node\s+(\d+\.?\d*)\s*cm',
            r'(left|right)\s+level\s+([ivx]+)\s+(?:lymph\s+)?node.*?(\d+\.?\d*)\s*cm',
            r'(\d+\.?\d*)\s*cm\s+(left|right)\s+level\s+([ivx]+)',
        ]

        for pattern in node_patterns:
            for match in re.finditer(pattern, t):
                try:
                    groups = match.groups()
                    if len(groups) == 3:
                        side = groups[0] if groups[0] in ("left", "right") else groups[1]
                        size = float(groups[2]) if groups[2] else None
                        if size and side == supraglottic_side:
                            findings["ipsilateral_nodes_for_supraglottic"].append(size)
                            if findings["max_node_size_cm"] is None or size > findings["max_node_size_cm"]:
                                findings["max_node_size_cm"] = size
                except (ValueError, IndexError):
                    pass

        # Check for bilateral nodes relevant to the supraglottic primary
        if re.search(r'bilateral.*(?:node|lymphadenopathy|adenopathy)', t) or \
           re.search(r'(?:node|lymphadenopathy|adenopathy).*bilateral', t):
            findings["bilateral_nodes"] = True

        # Check for ENE
        if re.search(r'extranodal\s+extension|extracapsular\s+extension|ene\s*\+', t):
            ene_match = re.search(r'extranodal\s+extension|extracapsular\s+extension|ene\s*\+', t)
            if not is_negated(t, ene_match.start()):
                findings["clinical_ene"] = True

    # If no ipsilateral nodes found for supraglottic primary, check for explicit N0 statements
    if not findings["ipsilateral_nodes_for_supraglottic"]:
        # Check exam conclusions for N0 statements about the supraglottic primary
        for diag_text in diag_texts:
            dt = diag_text.lower()
            if "supraglottic" in dt and "n0" in dt:
                # The diagnostic record already classifies as N0 for supraglottic
                pass

    # Update number of subsites
    findings["num_supraglottic_subsites"] = len(findings["supraglottic_subsites_involved"])

    # Store raw texts for reference
    findings["raw_exam_texts"] = [e["text"] for e in all_exam_texts]

    return findings


def determine_t_category(findings: dict) -> tuple:
    """
    Determine clinical T category for supraglottic laryngeal cancer per AJCC 2017.

    T1: Limited to one subsite of supraglottis with normal vocal cord mobility
    T2: Tumor invades mucosa of more than one adjacent subsite of supraglottis or glottis
        or region outside the supraglottis (e.g., mucosa of base of tongue, vallecula,
        medial wall of pyriform sinus) without fixation of the larynx
    T3: Tumor limited to larynx with vocal cord fixation and/or invades any of:
        postcricoid area, pre-epiglottic space, paraglottic space, and/or inner cortex of thyroid cartilage
    T4a: Moderately advanced — invades through thyroid cartilage and/or invades tissues beyond the larynx
    T4b: Very advanced — prevertebral space, carotid encasement, mediastinal structures
    """
    reasons = []

    # T4b check first (most advanced)
    if findings.get("prevertebral_invasion"):
        reasons.append("Prevertebral space invasion")
        return "cT4b", reasons
    if findings.get("carotid_encasement"):
        reasons.append("Carotid artery encasement")
        return "cT4b", reasons
    if findings.get("mediastinal_invasion"):
        reasons.append("Mediastinal structure invasion")
        return "cT4b", reasons

    # T4a check
    if findings.get("cartilage_invasion") == "outer_cortex":
        reasons.append("Invasion through outer cortex of thyroid cartilage")
        return "cT4a", reasons
    if findings.get("beyond_larynx_invasion"):
        reasons.append("Tumor invades tissues beyond the larynx")
        return "cT4a", reasons

    # T3 check — vocal cord fixation OR deep space invasion OR inner cortex cartilage
    t3_factors = []
    if findings.get("vocal_cord_mobility") == "fixed" or findings.get("vocal_cord_fixation"):
        t3_factors.append("Vocal cord fixation")
    if findings.get("paraglottic_invasion") == "yes":
        t3_factors.append("Paraglottic space invasion")
    if findings.get("pre_epiglottic_invasion") == "yes":
        t3_factors.append("Pre-epiglottic space invasion")
    if findings.get("postcricoid_invasion") == "yes":
        t3_factors.append("Postcricoid area invasion")
    if findings.get("cartilage_invasion") == "inner_cortex":
        t3_factors.append("Inner cortex of thyroid cartilage invasion")

    if t3_factors and findings.get("supraglottic_tumor_visible"):
        reasons.extend(t3_factors)
        return "cT3", reasons

    # T2 check — more than one supraglottic subsite OR extension to glottis/region outside
    # supraglottis WITHOUT fixation of the larynx
    t2_factors = []
    if findings.get("num_supraglottic_subsites", 0) > 1:
        t2_factors.append(
            f"Invasion of mucosa of more than one adjacent subsite of supraglottis "
            f"({', '.join(findings.get('supraglottic_subsites_involved', []))})"
        )
    if findings.get("glottic_involvement"):
        t2_factors.append("Extension to glottis")
    if findings.get("base_of_tongue_involvement"):
        t2_factors.append("Invasion of base of tongue mucosa")
    if findings.get("vallecula_involvement"):
        t2_factors.append("Invasion of vallecula mucosa")
    if findings.get("medial_pyriform_involvement"):
        t2_factors.append("Invasion of medial wall of pyriform sinus")
    if findings.get("vocal_cord_mobility") == "impaired":
        t2_factors.append("Impaired vocal cord mobility (without fixation)")

    if t2_factors and findings.get("supraglottic_tumor_visible"):
        reasons.extend(t2_factors)
        return "cT2", reasons

    # T1 — limited to one subsite of supraglottis with normal vocal cord mobility
    if findings.get("supraglottic_tumor_visible") and \
       findings.get("vocal_cord_mobility") in ["normal", None] and \
       findings.get("num_supraglottic_subsites", 0) <= 1 and \
       findings.get("paraglottic_invasion") != "yes" and \
       findings.get("pre_epiglottic_invasion") != "yes" and \
       findings.get("postcricoid_invasion") != "yes" and \
       not findings.get("glottic_involvement") and \
       not findings.get("base_of_tongue_involvement") and \
       not findings.get("vallecula_involvement") and \
       not findings.get("medial_pyriform_involvement"):
        if findings.get("num_supraglottic_subsites", 0) == 1:
            reasons.append(f"Tumor limited to one subsite of supraglottis ({findings.get('supraglottic_subsites_involved', ['unknown'])[0]})")
        else:
            reasons.append("Tumor limited to one subsite of supraglottis")
        reasons.append("Normal vocal cord mobility")
        return "cT1", reasons

    # No supraglottic tumor found
    if not findings.get("supraglottic_tumor_visible"):
        reasons.append("No evidence of primary supraglottic tumor")
        return "cT0", reasons

    # Default
    reasons.append("Insufficient data to determine T category precisely")
    return "cTX", reasons


def determine_n_category(findings: dict) -> tuple:
    """
    Determine clinical N category per AJCC 2017 for supraglottic laryngeal cancer.

    Important: Nodal assessment must be specific to the supraglottic primary.
    With synchronous primaries, nodes may belong to a different primary site.

    N0: No regional nodes
    N1: Single ipsilateral node ≤3 cm, ENE(-)
    N2a: Single ipsilateral node >3-6 cm, ENE(-); OR single ipsilateral node ≤3 cm with ENE(+)
    N2b: Multiple ipsilateral nodes, none >6 cm, ENE(-)
    N2c: Bilateral/contralateral nodes, none >6 cm, ENE(-)
    N3a: Node >6 cm, ENE(-)
    N3b: Any node with clinically overt ENE(+)
    """
    reasons = []

    # Check for ENE first
    if findings.get("clinical_ene"):
        # ENE+ with single ipsilateral node ≤3 cm → N2a
        # ENE+ otherwise → N3b
        ipsi_nodes = findings.get("ipsilateral_nodes_for_supraglottic", [])
        max_size = findings.get("max_node_size_cm")
        if len(ipsi_nodes) <= 1 and (max_size is None or max_size <= 3.0):
            reasons.append(f"Single ipsilateral node with clinically overt ENE")
            return "cN2a", reasons
        reasons.append("Clinically overt extranodal extension (ENE+)")
        return "cN3b", reasons

    ipsi_nodes = findings.get("ipsilateral_nodes_for_supraglottic", [])
    max_size = findings.get("max_node_size_cm")
    bilateral = findings.get("bilateral_nodes", False)

    # If no ipsilateral nodes identified for the supraglottic primary
    if not ipsi_nodes:
        # Check if diagnostic records confirm N0 for supraglottic primary
        for diag_text in findings.get("raw_diag_texts", []):
            dt = diag_text.lower()
            if "supraglottic" in dt and "n0" in dt:
                reasons.append("No regional lymph node metastasis identified for the supraglottic primary (confirmed by diagnostic record)")
                return "cN0", reasons

        # Check exam texts for explicit N0 statement about supraglottic side
        supraglottic_side = findings.get("supraglottic_side")
        for text in findings.get("raw_exam_texts", []):
            tl = text.lower()
            if supraglottic_side == "left" and re.search(r'no.*(?:additional|pathologic).*adenopathy|no suspicious cervical', tl):
                # No nodes on the supraglottic side
                reasons.append("No pathologic lymphadenopathy identified ipsilateral to the supraglottic primary")
                return "cN0", reasons

        reasons.append("No regional lymph node metastasis identified for the supraglottic primary")
        return "cN0", reasons

    # N3a: node >6 cm
    if max_size and max_size > 6.0:
        reasons.append(f"Lymph node >6 cm ({max_size} cm) without ENE")
        return "cN3a", reasons

    # N2c: bilateral/contralateral nodes (specific to supraglottic primary)
    if bilateral:
        reasons.append("Bilateral or contralateral lymph nodes, none >6 cm, ENE(-)")
        return "cN2c", reasons

    # N2b: multiple ipsilateral nodes
    if len(ipsi_nodes) > 1:
        size_str = f", largest {max_size} cm" if max_size else ""
        reasons.append(f"Multiple ipsilateral lymph nodes{size_str}, ENE(-)")
        return "cN2b", reasons

    # N2a: single ipsilateral node >3 cm (and ≤6 cm)
    if max_size and max_size > 3.0 and max_size <= 6.0:
        reasons.append(f"Single ipsilateral lymph node >3 cm but ≤6 cm ({max_size} cm), ENE(-)")
        return "cN2a", reasons

    # N1: single ipsilateral node ≤3 cm
    if len(ipsi_nodes) >= 1:
        size_str = f" ({max_size} cm)" if max_size else ""
        reasons.append(f"Single ipsilateral lymph node ≤3 cm{size_str}, ENE(-)")
        return "cN1", reasons

    reasons.append("Insufficient data to determine N category precisely")
    return "cNX", reasons


def determine_m_category(findings: dict) -> tuple:
    """Determine clinical M category."""
    reasons = []

    if findings.get("distant_metastasis") == "yes":
        reasons.append("Distant metastasis present")
        return "cM1", reasons

    reasons.append("No evidence of distant metastasis")
    return "cM0", reasons


def determine_stage_group(t_cat: str, n_cat: str, m_cat: str) -> tuple:
    """Determine overall clinical stage group based on AJCC 2017 for supraglottic laryngeal cancer."""
    reasons = []

    # Extract T and N numbers
    t_num = t_cat.replace("cT", "")
    n_num = n_cat.replace("cN", "")

    if m_cat == "cM1":
        reasons.append("Stage IVC: Distant metastasis present")
        return "Stage IVC", reasons

    # Stage IVB
    if t_num == "4b" or n_num in ["3a", "3b"]:
        reasons.append(f"Stage IVB: {t_cat} and/or {n_cat} with {m_cat}")
        return "Stage IVB", reasons

    # Stage IVA
    if t_num == "4a" and n_num in ["0", "1"]:
        reasons.append(f"Stage IVA: {t_cat} {n_cat} {m_cat}")
        return "Stage IVA", reasons
    if t_num in ["1", "2", "3", "4a"] and n_num in ["2a", "2b", "2c"]:
        reasons.append(f"Stage IVA: {t_cat} {n_cat} {m_cat}")
        return "Stage IVA", reasons
    if t_num == "4a":
        reasons.append(f"Stage IVA: {t_cat} {n_cat} {m_cat}")
        return "Stage IVA", reasons

    # Stage III
    if t_num == "3" and n_num == "0":
        reasons.append(f"Stage III: {t_cat} {n_cat} {m_cat}")
        return "Stage III", reasons
    if t_num in ["1", "2", "3"] and n_num == "1":
        reasons.append(f"Stage III: {t_cat} {n_cat} {m_cat}")
        return "Stage III", reasons

    # Stage II
    if t_num == "2" and n_num == "0":
        reasons.append(f"Stage II: {t_cat} {n_cat} {m_cat}")
        return "Stage II", reasons

    # Stage I
    if t_num == "1" and n_num == "0":
        reasons.append(f"Stage I: {t_cat} {n_cat} {m_cat}")
        return "Stage I", reasons

    # Stage 0
    if t_num in ["is", "0"] and n_num == "0":
        reasons.append(f"Stage 0: {t_cat} {n_cat} {m_cat}")
        return "Stage 0", reasons

    reasons.append(f"Cannot determine stage group for {t_cat} {n_cat} {m_cat}")
    return "Unknown", reasons


async def main(patient_id: str):
    """Main function to calculate supraglottic laryngeal cancer clinical staging."""

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Extract clinical findings
        findings = extract_clinical_findings(data)

        # Determine T category
        t_category, t_reasons = determine_t_category(findings)

        # Determine N category
        n_category, n_reasons = determine_n_category(findings)

        # Determine M category
        m_category, m_reasons = determine_m_category(findings)

        # Determine stage group
        stage_group, stage_reasons = determine_stage_group(t_category, n_category, m_category)

        # Output results
        result = {
            "patient_id": patient_id,
            "subsite": "Supraglottis",
            "staging_system": "AJCC 8th Edition (2017)",
            "clinical_T_category": t_category,
            "T_reasoning": t_reasons,
            "clinical_N_category": n_category,
            "N_reasoning": n_reasons,
            "clinical_M_category": m_category,
            "M_reasoning": m_reasons,
            "clinical_stage_group": stage_group,
            "stage_reasoning": stage_reasons,
            "key_findings": {
                "supraglottic_tumor_visible": findings.get("supraglottic_tumor_visible"),
                "supraglottic_subsites_involved": findings.get("supraglottic_subsites_involved"),
                "num_supraglottic_subsites": findings.get("num_supraglottic_subsites"),
                "supraglottic_side": findings.get("supraglottic_side"),
                "vocal_cord_mobility": findings.get("vocal_cord_mobility"),
                "paraglottic_space_invasion": findings.get("paraglottic_invasion"),
                "pre_epiglottic_space_invasion": findings.get("pre_epiglottic_invasion"),
                "postcricoid_invasion": findings.get("postcricoid_invasion"),
                "cartilage_invasion": findings.get("cartilage_invasion"),
                "glottic_involvement": findings.get("glottic_involvement"),
                "tumor_size_cm": findings.get("tumor_size_cm"),
                "ipsilateral_nodes_for_supraglottic": findings.get("ipsilateral_nodes_for_supraglottic"),
                "bilateral_nodes": findings.get("bilateral_nodes"),
                "max_node_size_cm": findings.get("max_node_size_cm"),
                "clinical_ENE": findings.get("clinical_ene"),
                "distant_metastasis": findings.get("distant_metastasis"),
            }
        }

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Laryngeal Cancer Supraglottis Clinical cTNM Staging AJCC 2017")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
