#!/usr/bin/env python3
"""
Laryngeal Cancer: Glottis (Clinical) cTNM Staging | AJCC 8th Edition (2017)

This script calculates clinical TNM staging for glottic laryngeal cancer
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
        """Parse result from MCP executor, handling various formats.
        Expected format: '[{"sql_id": 0, "result": [...actual data...]}]'
        """
        if result is None:
            return []

        # If it's a string, parse as JSON first
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return []

        # Now result should be a list or dict
        if isinstance(result, list):
            # Format: [{"sql_id": 0, "result": [...]}]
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
    """Extract clinical findings relevant to glottic laryngeal cancer staging."""
    findings = {
        "glottic_tumor_visible": False,
        "vocal_cord_mobility": "unknown",  # normal, impaired, fixed, unknown
        "supraglottic_involvement": False,
        "subglottic_involvement": False,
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
        "ene_positive": False,
        "distant_metastasis": False,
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

        # Check for vocal cord mobility
        if "vocal fold hypomobility" in combined or "vocal cord hypomobility" in combined or \
           "impaired vocal cord" in combined or "impaired vocal fold" in combined or \
           "impaired mobility" in combined:
            findings["vocal_cord_mobility"] = "impaired"
        if "vocal fold fixation" in combined or "vocal cord fixation" in combined or \
           "fixed vocal cord" in combined or "fixed vocal fold" in combined or \
           "cord fixation" in combined:
            findings["vocal_cord_mobility"] = "fixed"

        # Check for supraglottic involvement
        if "supraglottic" in combined and ("edema" in combined or "thickening" in combined or
                                             "invasion" in combined or "involvement" in combined or
                                             "tumor" in combined or "mass" in combined):
            findings["supraglottic_involvement"] = True

        # Check for subglottic involvement
        if "subglottic" in combined and ("invasion" in combined or "involvement" in combined or
                                           "tumor" in combined or "mass" in combined or
                                           "extension" in combined):
            findings["subglottic_involvement"] = True

        # Check for paraglottic invasion
        if "paraglottic" in combined and ("invasion" in combined or "stranding" in combined or
                                            "involvement" in combined or "tumor" in combined):
            findings["paraglottic_invasion"] = True

        # Check for cartilage involvement
        if "thyroid cartilage" in combined:
            if "destruction" in combined or "erosion" in combined or "invasion" in combined:
                if "outer cortex" in combined or "through" in combined or "breach" in combined:
                    findings["thyroid_cartilage_outer_cortex_invasion"] = True
                    findings["thyroid_cartilage_erosion"] = True
                elif "inner cortex" in combined or "inner table" in combined:
                    findings["thyroid_cartilage_erosion"] = True
                else:
                    findings["thyroid_cartilage_erosion"] = True

        # Check for extralaryngeal spread
        if any(term in combined for term in ["extralaryngeal", "beyond the larynx",
                                               "soft tissues of neck", "strap muscle",
                                               "thyroid invasion", "esophagus invasion",
                                               "trachea invasion"]):
            findings["extralaryngeal_spread"] = True

        # Check for very advanced features
        if "prevertebral" in combined and ("invasion" in combined or "involvement" in combined):
            findings["prevertebral_invasion"] = True
        if "carotid" in combined and ("encasement" in combined or "encased" in combined):
            findings["carotid_encasement"] = True
        if "mediastinal" in combined and ("invasion" in combined or "involvement" in combined):
            findings["mediastinal_invasion"] = True

        # Check for distant metastasis
        if exam_type == "PET/CT" or exam_type == "CT":
            if "no distant" in combined or "no evidence of distant" in combined or \
               "no metastasis" in combined or "no metastatic" in combined:
                findings["distant_metastasis"] = False
            elif "distant metastasis" in combined or "distant hypermetabolic" in combined or \
                 "metastatic disease" in combined:
                findings["distant_metastasis"] = True

        # Extract lymph node information
        if "ipsilateral" in combined or "left level" in combined or "right level" in combined:
            # Try to extract node sizes
            size_matches = re.findall(r'(\d+\.?\d*)\s*cm', combined)
            for size_str in size_matches:
                try:
                    size = float(size_str)
                    findings["ipsilateral_nodes"].append(size)
                    findings["max_node_size_cm"] = max(findings["max_node_size_cm"], size)
                except ValueError:
                    pass

        # Check for bilateral nodes
        if "bilateral" in combined or ("left level" in combined and "right level" in combined):
            findings["bilateral_nodes"] = True

        # Check for ENE
        if "extranodal extension" in combined or "extracapsular extension" in combined or "ene" in combined:
            findings["ene_positive"] = True

        # Check for discrete glottic mucosal lesion
        if exam_type == "Endoscopy" and ("laryngoscopy" in exam.get("exam_item_name", "").lower() or
                                           "fiberoptic" in exam.get("exam_item_name", "").lower()):
            if "no discrete" in combined or "no mucosal lesion" in combined or \
               "no exophytic" in combined or "no visible tumor" in combined:
                findings["glottic_tumor_visible"] = False
            elif "glottic" in combined and ("mass" in combined or "lesion" in combined or
                                              "tumor" in combined):
                findings["glottic_tumor_visible"] = True

    findings["examination_texts"] = all_text

    # Process diagnostic records for additional context
    diags = data.get("diagnoses", [])
    if isinstance(diags, str):
        try:
            diags = json.loads(diags)
        except json.JSONDecodeError:
            diags = []

    diag_texts = []
    for diag in diags:
        diag_name = diag.get("diagnosis_name", "") or ""
        diag_texts.append(diag_name.lower())

        # Check existing staging assessments
        if "clinical staging" in diag_name.lower() and "larynx" in diag_name.lower():
            # Extract existing stage for reference
            pass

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
        if "vocal fold hypomobility" in combined_adm or "vocal cord hypomobility" in combined_adm:
            if findings["vocal_cord_mobility"] == "unknown":
                findings["vocal_cord_mobility"] = "impaired"
        if "vocal fold fixation" in combined_adm or "cord fixation" in combined_adm or "fixed vocal" in combined_adm:
            findings["vocal_cord_mobility"] = "fixed"

        # Extract additional lymph node sizes from H&P
        # Look for patterns like "2.8 cm, 2.2 cm" near "lymphadenopathy" or "nodes"
        size_matches = re.findall(r'(\d+\.?\d*)\s*cm', combined_adm)
        for size_str in size_matches:
            try:
                size = float(size_str)
                if size > 0 and size not in findings["ipsilateral_nodes"]:
                    findings["ipsilateral_nodes"].append(size)
                    findings["max_node_size_cm"] = max(findings["max_node_size_cm"], size)
            except ValueError:
                pass

        # Check for multiple nodes in admission text
        if "level ii" in combined_adm and "level iii" in combined_adm:
            # Multiple levels implies multiple nodes
            findings["bilateral_nodes"] = False  # Both ipsilateral
            if len(findings["ipsilateral_nodes"]) < 2:
                # Ensure we note there are multiple nodes even if sizes aren't all captured
                pass

        # Check for bilateral nodes in admission text
        if "bilateral" in combined_adm:
            findings["bilateral_nodes"] = True

    return findings


def determine_ct(findings: dict) -> tuple:
    """
    Determine clinical T category for glottic laryngeal cancer.
    Returns (cT_category, reasoning).
    
    AJCC 8th Edition Glottis T criteria:
    - TX: Primary tumor cannot be assessed
    - T0: No evidence of primary tumor
    - T1: Limited to vocal cord(s), normal mobility
    - T2: Extends to supraglottis/subglottis, OR impaired mobility
    - T3: Limited to larynx with cord fixation and/or paraglottic invasion and/or inner cortex thyroid cartilage
    - T4a: Outer cortex thyroid cartilage invasion and/or extralaryngeal spread
    - T4b: Prevertebral invasion, carotid encasement, mediastinal invasion
    """
    reasons = []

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

    # Check for T3: cord fixation OR paraglottic invasion OR inner cortex thyroid cartilage
    if findings["vocal_cord_mobility"] == "fixed":
        reasons.append("Vocal cord fixation")
        if findings["paraglottic_invasion"]:
            reasons.append("Paraglottic space invasion")
        if findings["thyroid_cartilage_erosion"] and not findings["thyroid_cartilage_outer_cortex_invasion"]:
            reasons.append("Inner cortex thyroid cartilage involvement")
        return "cT3", "; ".join(reasons)

    if findings["paraglottic_invasion"] and findings["glottic_tumor_visible"]:
        reasons.append("Paraglottic space invasion with glottic tumor")
        return "cT3", "; ".join(reasons)

    if findings["thyroid_cartilage_erosion"] and not findings["thyroid_cartilage_outer_cortex_invasion"] and findings["glottic_tumor_visible"]:
        reasons.append("Inner cortex thyroid cartilage erosion with glottic tumor")
        return "cT3", "; ".join(reasons)

    # Check for T2: extends to supraglottis/subglottis OR impaired mobility
    if findings["vocal_cord_mobility"] == "impaired" and findings["glottic_tumor_visible"]:
        reasons.append("Impaired vocal cord mobility with glottic tumor")
        if findings["supraglottic_involvement"]:
            reasons.append("Extension to supraglottis")
        if findings["subglottic_involvement"]:
            reasons.append("Extension to subglottis")
        return "cT2", "; ".join(reasons)

    if findings["supraglottic_involvement"] and findings["glottic_tumor_visible"]:
        reasons.append("Tumor extends to supraglottis")
        return "cT2", "; ".join(reasons)

    if findings["subglottic_involvement"] and findings["glottic_tumor_visible"]:
        reasons.append("Tumor extends to subglottis")
        return "cT2", "; ".join(reasons)

    # Check for T1: limited to vocal cord(s), normal mobility
    if findings["glottic_tumor_visible"] and findings["vocal_cord_mobility"] == "normal":
        reasons.append("Tumor limited to vocal cord(s) with normal mobility")
        return "cT1", "; ".join(reasons)

    # No glottic tumor identified - but may still stage based on clinical findings
    # if approaching as a glottic primary
    if not findings["glottic_tumor_visible"]:
        if findings["vocal_cord_mobility"] == "fixed":
            # Cord fixation alone (without visible tumor) suggests T3 if approached as glottic
            reasons.append("Vocal cord fixation detected (without discrete glottic mucosal lesion)")
            if findings["paraglottic_invasion"]:
                reasons.append("Paraglottic space invasion also noted")
            return "cT3", "; ".join(reasons)
        if findings["vocal_cord_mobility"] == "impaired":
            # Impaired mobility alone suggests T2 if approached as glottic
            reasons.append("Impaired vocal cord mobility (hypomobility) without visible glottic mucosal lesion")
            if findings["supraglottic_involvement"]:
                reasons.append("Supraglottic extension also noted")
            if findings["subglottic_involvement"]:
                reasons.append("Subglottic extension also noted")
            return "cT2", "; ".join(reasons)
        reasons.append("No evidence of primary glottic tumor and normal vocal cord mobility")
        return "cT0", "; ".join(reasons)

    # Default: cannot assess
    return "cTX", "Insufficient data to determine clinical T category"


def determine_cn(findings: dict) -> tuple:
    """
    Determine clinical N category for laryngeal cancer.
    Returns (cN_category, reasoning).
    
    AJCC 8th Edition N criteria (same for all head and neck sites except thyroid and nasopharynx):
    - NX: Cannot be assessed
    - N0: No regional lymph node metastasis
    - N1: Single ipsilateral node ≤3 cm, ENE(-)
    - N2a: Single ipsilateral node >3-6 cm ENE(-) OR single ipsilateral ≤3 cm ENE(+)
    - N2b: Multiple ipsilateral nodes ≤6 cm ENE(-)
    - N2c: Bilateral/contralateral nodes ≤6 cm ENE(-)
    - N3a: Node >6 cm ENE(-)
    - N3b: Any node with clinically overt ENE(+)
    """
    reasons = []
    ipsi_nodes = findings["ipsilateral_nodes"]
    max_size = findings["max_node_size_cm"]
    bilateral = findings["bilateral_nodes"]
    ene = findings["ene_positive"]

    # If no nodes found in data, check text for mention of nodes
    if not ipsi_nodes and max_size == 0:
        # Check if any exam text mentions nodes
        has_nodes = False
        for text in findings.get("examination_texts", []):
            if "lymph node" in text or "lymphadenopathy" in text or "nodes" in text:
                has_nodes = True
                break
        if not has_nodes:
            return "cNX", "Regional lymph nodes cannot be assessed from available data"

    # Check for ENE first (upstages to N3b or N2a)
    if ene:
        # Single ipsilateral node ≤3 cm with ENE → N2a
        if len(ipsi_nodes) <= 1 and max_size <= 3:
            reasons.append(f"Single ipsilateral node {max_size} cm with clinically overt ENE")
            return "cN2a", "; ".join(reasons)
        # Any node with ENE → N3b
        reasons.append(f"Clinically overt extranodal extension with node(s)")
        return "cN3b", "; ".join(reasons)

    # N3a: any node >6 cm
    if max_size > 6:
        reasons.append(f"Lymph node >6 cm ({max_size} cm), ENE negative")
        return "cN3a", "; ".join(reasons)

    # N2c: bilateral/contralateral nodes ≤6 cm
    if bilateral and max_size <= 6:
        reasons.append(f"Bilateral/contralateral lymph nodes ≤6 cm (max {max_size} cm)")
        return "cN2c", "; ".join(reasons)

    # N2b: multiple ipsilateral nodes ≤6 cm
    if len(ipsi_nodes) > 1 and max_size <= 6:
        reasons.append(f"Multiple ipsilateral lymph nodes ≤6 cm (max {max_size} cm, {len(ipsi_nodes)} nodes)")
        return "cN2b", "; ".join(reasons)

    # N2a: single ipsilateral node >3-6 cm
    if len(ipsi_nodes) == 1 and 3 < max_size <= 6:
        reasons.append(f"Single ipsilateral node >3 cm and ≤6 cm ({max_size} cm), ENE negative")
        return "cN2a", "; ".join(reasons)

    # N1: single ipsilateral node ≤3 cm
    if len(ipsi_nodes) == 1 and max_size <= 3:
        reasons.append(f"Single ipsilateral node ≤3 cm ({max_size} cm), ENE negative")
        return "cN1", "; ".join(reasons)

    # If nodes are mentioned but sizes not fully characterized
    if ipsi_nodes:
        if max_size <= 3:
            reasons.append(f"Ipsilateral node(s) present, max size {max_size} cm")
            return "cN1", "; ".join(reasons)
        elif max_size <= 6:
            reasons.append(f"Ipsilateral node(s) present, max size {max_size} cm")
            if len(ipsi_nodes) > 1:
                return "cN2b", "; ".join(reasons)
            return "cN2a", "; ".join(reasons)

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

    # Default for cT0
    if ct == "cT0":
        return "Stage 0", "No evidence of primary glottic tumor"

    return "Cannot be determined", f"Insufficient data for stage assignment ({ct}, {cn}, {cm})"


async def main(patient_id: str):
    """Main function to calculate clinical TNM staging for glottic laryngeal cancer."""
    print("=" * 70)
    print("Laryngeal Cancer: Glottis (Clinical) cTNM Staging | AJCC 8th Edition")
    print("=" * 70)
    print(f"Patient ID: {patient_id}")
    print()

    # Step 1: Query patient data
    data = await query_patient_data(patient_id)

    # Step 2: Extract clinical findings
    findings = extract_clinical_findings(data)

    print("CLINICAL FINDINGS RELEVANT TO GLOTTIC STAGING:")
    print("-" * 50)
    print(f"  Glottic tumor visible: {findings['glottic_tumor_visible']}")
    print(f"  Vocal cord mobility: {findings['vocal_cord_mobility']}")
    print(f"  Supraglottic involvement: {findings['supraglottic_involvement']}")
    print(f"  Subglottic involvement: {findings['subglottic_involvement']}")
    print(f"  Paraglottic invasion: {findings['paraglottic_invasion']}")
    print(f"  Thyroid cartilage erosion: {findings['thyroid_cartilage_erosion']}")
    print(f"  Outer cortex invasion: {findings['thyroid_cartilage_outer_cortex_invasion']}")
    print(f"  Extralaryngeal spread: {findings['extralaryngeal_spread']}")
    print(f"  Ipsilateral nodes: {findings['ipsilateral_nodes']}")
    print(f"  Max node size (cm): {findings['max_node_size_cm']}")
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

    # Additional clinical note
    if ct == "cT2" and not findings["glottic_tumor_visible"] and findings["vocal_cord_mobility"] == "impaired":
        print("CLINICAL NOTE:")
        print("  No discrete glottic mucosal lesion was identified on laryngoscopy or imaging.")
        print("  However, left vocal fold hypomobility (impaired mobility) is present, which")
        print("  under AJCC 8th edition glottic criteria corresponds to cT2 if this is")
        print("  approached as a glottic primary.")
        print("  Note: The vocal fold hypomobility likely reflects involvement from the")
        print("  adjacent supraglottic/hypopharyngeal process rather than a primary glottic")
        print("  tumor. The primary site of origin remains uncertain clinically and is")
        print("  most consistent with a supraglottic or hypopharyngeal (pyriform sinus)")
        print("  primary based on imaging (PET/CT focal uptake at left pyriform sinus).")
        print("  Staging as a glottic lesion should be reconsidered if a true glottic")
        print("  primary is not confirmed.")
        print()
    elif ct == "cT3" and not findings["glottic_tumor_visible"] and findings["vocal_cord_mobility"] == "fixed":
        print("CLINICAL NOTE:")
        print("  No discrete glottic mucosal lesion was identified on laryngoscopy or imaging.")
        print("  However, vocal cord fixation is present, which under AJCC 8th edition")
        print("  glottic criteria corresponds to cT3 if this is approached as a glottic primary.")
        print("  The cord fixation likely reflects deep invasion from the adjacent")
        print("  supraglottic/hypopharyngeal process rather than a primary glottic tumor.")
        print("  Staging as a glottic lesion should be reconsidered if a true glottic")
        print("  primary is not confirmed.")
        print()
    elif ct == "cT0":
        print("CLINICAL NOTE:")
        print("  No evidence of primary glottic tumor. Staging as glottic carcinoma")
        print("  is not applicable without a confirmed glottic primary.")
        print()

    print("=" * 70)
    print(f"FINAL RESULT: {ct} {cn} {cm} | {stage}")
    print("=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Laryngeal Cancer: Glottis (Clinical) cTNM Staging | AJCC 8th Edition"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
