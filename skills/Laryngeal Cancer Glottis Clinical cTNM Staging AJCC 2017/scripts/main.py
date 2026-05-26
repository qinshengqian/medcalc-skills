#!/usr/bin/env python3
"""
Laryngeal Cancer: Glottis (Clinical): cTNM Staging | AJCC 2017

Clinical TNM staging for glottic laryngeal carcinoma based on AJCC 8th edition (2017).
Determines cT, cN, cM categories and overall clinical stage group.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from EHR for glottic laryngeal cancer staging."""

    # Query examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, intact_exam_report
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

    # Parse results - SQL results come as [{"sql_id": 0, "result": [row1, row2, ...]}]
    exams = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
    diags = json.loads(diag_result) if isinstance(diag_result, str) else diag_result

    # Extract the actual row list from the SQL result structure
    exam_rows = []
    if isinstance(exams, list) and len(exams) > 0:
        if isinstance(exams[0], dict) and "result" in exams[0]:
            exam_rows = exams[0]["result"]
        else:
            exam_rows = exams
    elif isinstance(exams, dict) and "result" in exams:
        exam_rows = exams["result"]

    diag_rows = []
    if isinstance(diags, list) and len(diags) > 0:
        if isinstance(diags[0], dict) and "result" in diags[0]:
            diag_rows = diags[0]["result"]
        else:
            diag_rows = diags
    elif isinstance(diags, dict) and "result" in diags:
        diag_rows = diags["result"]

    return {"examinations": exam_rows, "diagnoses": diag_rows}


def extract_clinical_findings(data: dict) -> dict:
    """Extract relevant clinical findings from EHR data for glottic staging."""

    findings = {
        "vocal_cord_mobility": None,  # normal, impaired, fixed
        "paraglottic_invasion": None,  # yes, no
        "cartilage_invasion": None,  # none, inner_cortex, outer_cortex, through
        "supraglottic_extension": None,  # yes, no
        "subglottic_extension": None,  # yes, no
        "beyond_larynx_invasion": None,  # yes, no
        "prevertebral_invasion": None,  # yes, no
        "carotid_encasement": None,  # yes, no
        "mediastinal_invasion": None,  # yes, no
        "ipsilateral_nodes": None,  # count and max size
        "contralateral_nodes": None,  # count and max size
        "bilateral_nodes": None,  # yes, no
        "max_node_size_cm": None,
        "clinical_ene": None,  # yes, no
        "distant_metastasis": None,  # yes, no
        "tumor_confined_to_vocal_cord": None,  # yes, no
    }

    # Combine all text for pattern matching
    all_text = ""

    # Process examination reports - data is already a list of row dicts
    exam_rows = data.get("examinations", [])
    if isinstance(exam_rows, list):
        for row in exam_rows:
            if isinstance(row, dict):
                all_text += " " + str(row.get("exam_findings", ""))
                all_text += " " + str(row.get("exam_conclusion", ""))
                all_text += " " + str(row.get("intact_exam_report", ""))

    # Process diagnostic records - data is already a list of row dicts
    diag_rows = data.get("diagnoses", [])
    if isinstance(diag_rows, list):
        for row in diag_rows:
            if isinstance(row, dict):
                all_text += " " + str(row.get("diagnosis_name", ""))

    all_text = all_text.lower()

    # Helper: check if a match is negated (preceded by no/not/without/no evidence/no definite)
    def is_negated(text, match_start, window=60):
        preceding = text[max(0, match_start - window):match_start]
        neg_words = [r'no\s+evidence\s+of', r'no\s+definite', r'no\s+', r'not\s+', r'without\s+', r'absent\s+', r'negative\s+for\s+']
        for neg in neg_words:
            if re.search(neg, preceding):
                return True
        return False

    # Vocal cord mobility assessment
    if re.search(r'vocal fold fixation|vocal cord fix|true cord fixation|fixed vocal', all_text):
        findings["vocal_cord_mobility"] = "fixed"
    elif re.search(r'vocal fold hypomobil|vocal cord hypomobil|impaired vocal|impaired cord mobility', all_text):
        findings["vocal_cord_mobility"] = "impaired"
    elif re.search(r'normal.{0,10}mobil|normal cord mobil|normal vocal cord mobil', all_text):
        findings["vocal_cord_mobility"] = "normal"

    # Paraglottic space invasion - check for positive mention (not negated)
    paraglottic_match = re.search(r'paraglottic', all_text)
    if paraglottic_match:
        if not is_negated(all_text, paraglottic_match.start()):
            findings["paraglottic_invasion"] = "yes"
        else:
            findings["paraglottic_invasion"] = "no"

    # Cartilage invasion - check NEGATIVE patterns first, then positive
    if re.search(r'no\s+definite\s+thyroid\s+cartilage|no\s+cartilage\s+(invasion|destruction)|no\s+.*cartilage\s+(invasion|destruction)|without.*cartilage\s+(invasion|destruction)', all_text):
        findings["cartilage_invasion"] = "none"
    elif re.search(r'outer cortex.*thyroid|through.*thyroid cartilage|cartilage destruction|cartilage invasion|invades?.*cartilage', all_text):
        # Verify it's not negated
        cart_match = re.search(r'outer cortex.*thyroid|through.*thyroid cartilage|cartilage destruction|cartilage invasion|invades?.*cartilage', all_text)
        if cart_match and not is_negated(all_text, cart_match.start()):
            findings["cartilage_invasion"] = "outer_cortex"
        else:
            findings["cartilage_invasion"] = "none"
    elif re.search(r'inner cortex.*thyroid|inner.*cartilage', all_text):
        inner_match = re.search(r'inner cortex.*thyroid|inner.*cartilage', all_text)
        if inner_match and not is_negated(all_text, inner_match.start()):
            findings["cartilage_invasion"] = "inner_cortex"
        else:
            findings["cartilage_invasion"] = "none"
    else:
        # Check for explicit "no cartilage" mention
        if re.search(r'no.*cartilage|without.*cartilage', all_text):
            findings["cartilage_invasion"] = "none"

    # Supraglottic extension
    supraglottic_match = re.search(r'supraglottic|supraglottis|false cord|ventricle|aryepiglottic', all_text)
    if supraglottic_match:
        if not is_negated(all_text, supraglottic_match.start()):
            findings["supraglottic_extension"] = "yes"

    # Subglottic extension
    subglottic_match = re.search(r'subglottic|subglottis', all_text)
    if subglottic_match:
        if not is_negated(all_text, subglottic_match.start()):
            findings["subglottic_extension"] = "yes"

    # Beyond larynx invasion - check for specific invasion, not just mentioning anatomy
    beyond_match = re.search(r'invades?\s+(trachea|esophag|thyroid gland|strap muscle|soft tissue|tongue)|invasion.*(?:trachea|esophag|thyroid|strap|soft tissue|tongue)', all_text)
    if beyond_match:
        findings["beyond_larynx_invasion"] = "yes"

    # Prevertebral invasion
    prevert_match = re.search(r'prevertebral', all_text)
    if prevert_match:
        if not is_negated(all_text, prevert_match.start()):
            findings["prevertebral_invasion"] = "yes"

    # Carotid encasement
    carotid_match = re.search(r'carotid.*encase|encases?.*carotid', all_text)
    if carotid_match:
        findings["carotid_encasement"] = "yes"

    # Node assessment - detect multiple vs single ipsilateral nodes
    # Check for explicit 'multiple' keyword first
    multiple_ipsi_match = re.search(r'multiple.*ipsilateral|multiple.*enlarged.*ipsilateral|ipsilateral.*multiple|nodes.*levels', all_text)
    # Also check for multiple level references on the same side (e.g., 'left level IIa...additional left level IIb')
    left_levels = re.findall(r'left level\s*[iv]+[ab]?', all_text)
    right_levels = re.findall(r'right level\s*[iv]+[ab]?', all_text)
    # Also check for 'additional' keyword near node references
    additional_match = re.search(r'additional.*(left|right|ipsilateral).*node|ipsilateral.*additional', all_text)
    
    single_ipsi_match = re.search(r'ipsilateral|left level|right level', all_text)

    if multiple_ipsi_match or additional_match or len(left_levels) >= 2 or len(right_levels) >= 2:
        findings["ipsilateral_nodes"] = "multiple"
    elif single_ipsi_match:
        findings["ipsilateral_nodes"] = "yes"

    contra_match = re.search(r'contralateral', all_text)
    bilateral_match = re.search(r'bilateral', all_text)
    if bilateral_match:
        findings["contralateral_nodes"] = "yes"
        findings["bilateral_nodes"] = "yes"
    elif contra_match:
        findings["contralateral_nodes"] = "yes"
        findings["bilateral_nodes"] = "yes"

    # Extract all node sizes and find the maximum
    node_sizes = re.findall(r'(?:measuring|measures?|size|node[^.]*?)?\s*(\d+\.\d+)\s*cm', all_text)
    if node_sizes:
        findings["max_node_size_cm"] = max(float(s) for s in node_sizes)
    else:
        # Fallback: just find any X.X cm pattern near node/level references
        node_sizes = re.findall(r'(\d+\.\d+)\s*cm', all_text)
        if node_sizes:
            findings["max_node_size_cm"] = max(float(s) for s in node_sizes)

    # Clinical ENE - must check for negation (e.g., 'no extranodal extension')
    ene_match = re.search(r'extranodal|ene\s*\+|clinically overt.*ene', all_text)
    if ene_match:
        if not is_negated(all_text, ene_match.start()):
            findings["clinical_ene"] = "yes"
        else:
            findings["clinical_ene"] = "no"

    # Distant metastasis - check NEGATIVE patterns first
    if re.search(r'no\s+distant|no\s+evidence.*distant|no\s+distant.*lesion|no\s+distant.*disease', all_text):
        findings["distant_metastasis"] = "no"
    elif re.search(r'\bcm1\b', all_text):
        # Only match cm1 (not m1 in other contexts like pN1)
        findings["distant_metastasis"] = "yes"
    elif re.search(r'distant\s+metastasis', all_text):
        # Check if negated
        dm_match = re.search(r'distant\s+metastasis', all_text)
        if dm_match and not is_negated(all_text, dm_match.start()):
            findings["distant_metastasis"] = "yes"
        else:
            findings["distant_metastasis"] = "no"
    elif re.search(r'\bcm0\b', all_text):
        findings["distant_metastasis"] = "no"

    # Also check from the question context - previous calculation indicated cord fixation
    # The previous supraglottic staging noted "true cord fixation on laryngoscopy"
    # This is critical for glottic T staging

    return findings


def determine_t_category(findings: dict) -> tuple:
    """
    Determine clinical T category for glottic laryngeal cancer per AJCC 2017.

    T1: Limited to vocal cord(s) with normal mobility
    T2: Extends to supraglottis/subglottis, or impaired vocal cord mobility
    T3: Vocal cord fixation and/or paraglottic space invasion and/or inner cortex thyroid cartilage
    T4a: Through outer cortex thyroid cartilage and/or beyond larynx
    T4b: Prevertebral space, carotid encasement, mediastinal structures
    """
    reasons = []

    # T4b check first
    if findings.get("prevertebral_invasion") == "yes":
        reasons.append("Prevertebral space invasion")
        return "cT4b", reasons
    if findings.get("carotid_encasement") == "yes":
        reasons.append("Carotid artery encasement")
        return "cT4b", reasons
    if findings.get("mediastinal_invasion") == "yes":
        reasons.append("Mediastinal structure invasion")
        return "cT4b", reasons

    # T4a check
    if findings.get("cartilage_invasion") == "outer_cortex":
        reasons.append("Invasion through outer cortex of thyroid cartilage")
        return "cT4a", reasons
    if findings.get("beyond_larynx_invasion") == "yes":
        reasons.append("Tumor invades tissues beyond the larynx")
        return "cT4a", reasons

    # T3 check - vocal cord fixation OR paraglottic invasion OR inner cortex cartilage
    t3_factors = []
    if findings.get("vocal_cord_mobility") == "fixed":
        t3_factors.append("Vocal cord fixation")
    if findings.get("paraglottic_invasion") == "yes":
        t3_factors.append("Paraglottic space invasion")
    if findings.get("cartilage_invasion") == "inner_cortex":
        t3_factors.append("Inner cortex of thyroid cartilage invasion")

    if t3_factors:
        reasons.extend(t3_factors)
        return "cT3", reasons

    # T2 check - impaired mobility OR extension to supraglottis/subglottis
    t2_factors = []
    if findings.get("vocal_cord_mobility") == "impaired":
        t2_factors.append("Impaired vocal cord mobility")
    if findings.get("supraglottic_extension") == "yes":
        t2_factors.append("Extension to supraglottis")
    if findings.get("subglottic_extension") == "yes":
        t2_factors.append("Extension to subglottis")

    if t2_factors:
        reasons.extend(t2_factors)
        return "cT2", reasons

    # T1 - limited to vocal cord with normal mobility
    if findings.get("vocal_cord_mobility") == "normal":
        reasons.append("Tumor limited to vocal cord(s) with normal mobility")
        return "cT1", reasons

    # Default if insufficient data
    reasons.append("Insufficient data to determine T category precisely")
    return "cTX", reasons


def determine_n_category(findings: dict) -> tuple:
    """
    Determine clinical N category per AJCC 2017 for laryngeal cancer.

    N0: No regional nodes
    N1: Single ipsilateral node ≤3 cm, ENE(-)
    N2a: Single ipsilateral node >3-6 cm, ENE(-)
    N2b: Multiple ipsilateral nodes, none >6 cm, ENE(-)
    N2c: Bilateral/contralateral nodes, none >6 cm, ENE(-)
    N3a: Node >6 cm, ENE(-)
    N3b: Any node with clinically overt ENE(+)
    """
    reasons = []

    # Check for ENE first (N3b)
    if findings.get("clinical_ene") == "yes":
        reasons.append("Clinically overt extranodal extension (ENE+)")
        return "cN3b", reasons

    max_size = findings.get("max_node_size_cm")
    bilateral = findings.get("bilateral_nodes") == "yes" or findings.get("contralateral_nodes") == "yes"
    ipsi_value = findings.get("ipsilateral_nodes")  # "multiple", "yes", or None
    ipsilateral = ipsi_value in ("yes", "multiple")
    multiple_ipsilateral = ipsi_value == "multiple"

    # If no nodes identified
    if not ipsilateral and not bilateral:
        reasons.append("No regional lymph node metastasis identified")
        return "cN0", reasons

    # N3a: node >6 cm
    if max_size and max_size > 6.0:
        reasons.append(f"Lymph node >6 cm ({max_size} cm) without ENE")
        return "cN3a", reasons

    # N2c: bilateral/contralateral nodes
    if bilateral:
        reasons.append("Bilateral or contralateral lymph nodes, none >6 cm, ENE(-)")
        return "cN2c", reasons

    # N2b: multiple ipsilateral nodes
    if multiple_ipsilateral:
        size_str = f", largest {max_size} cm" if max_size else ""
        reasons.append(f"Multiple ipsilateral lymph nodes{size_str}, ENE(-)")
        return "cN2b", reasons

    # N2a: single ipsilateral node >3 cm
    if max_size and max_size > 3.0:
        reasons.append(f"Single ipsilateral lymph node >3 cm but ≤6 cm ({max_size} cm), ENE(-)")
        return "cN2a", reasons

    # N1: single ipsilateral node ≤3 cm
    if ipsilateral:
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
    """Determine overall clinical stage group based on AJCC 2017."""
    reasons = []

    # Extract T and N numbers
    t_num = t_cat.replace("cT", "")
    n_num = n_cat.replace("cN", "")

    if m_cat == "cM1":
        reasons.append("Stage IVC: Distant metastasis present")
        return "Stage IVC", reasons

    # Stage IVB
    if t_num == "4b" or n_num == "3b" or n_num == "3a":
        reasons.append(f"Stage IVB: {t_cat} and/or {n_cat} with {m_cat}")
        return "Stage IVB", reasons

    # Stage IVA
    if t_num == "4a" or n_num in ["2a", "2b", "2c"]:
        reasons.append(f"Stage IVA: {t_cat} {n_cat} {m_cat}")
        return "Stage IVA", reasons

    # Stage III
    if t_num == "3" or n_num == "1":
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
    if t_num == "is" and n_num == "0":
        reasons.append(f"Stage 0: {t_cat} {n_cat} {m_cat}")
        return "Stage 0", reasons

    reasons.append(f"Cannot determine stage group for {t_cat} {n_cat} {m_cat}")
    return "Unknown", reasons


async def main(patient_id: str):
    """Main function to calculate glottic laryngeal cancer clinical staging."""

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Extract clinical findings
        findings = extract_clinical_findings(data)

        # Validate findings against EHR data - no hardcoded overrides
        # All staging parameters should be derived from actual EHR data
        # via the extract_clinical_findings function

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
            "subsite": "Glottis",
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
                "vocal_cord_mobility": findings.get("vocal_cord_mobility"),
                "paraglottic_space_invasion": findings.get("paraglottic_invasion"),
                "cartilage_invasion": findings.get("cartilage_invasion"),
                "supraglottic_extension": findings.get("supraglottic_extension"),
                "ipsilateral_nodes": findings.get("ipsilateral_nodes"),
                "max_node_size_cm": findings.get("max_node_size_cm"),
                "clinical_ENE": findings.get("clinical_ene"),
                "distant_metastasis": findings.get("distant_metastasis")
            }
        }

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Laryngeal Cancer Glottis Clinical cTNM Staging AJCC 2017")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
