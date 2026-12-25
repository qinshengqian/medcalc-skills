#!/usr/bin/env python3
"""
Nasal Cavity and Ethmoid Sinus Cancer (Clinical) - AJCC 2017 cTNM Staging Calculator

Determines clinical TNM stage for nasal cavity and ethmoid sinus carcinoma
based on AJCC Cancer Staging Manual, 8th Edition (2017).

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# =============================================================================
# AJCC 2017 cTNM Definitions for Nasal Cavity and Ethmoid Sinus Cancer
# =============================================================================

T_CATEGORIES = {
    "cTX": "Primary tumor cannot be assessed",
    "cT0": "No evidence of primary tumor",
    "cTis": "Carcinoma in situ",
    "cT1": "Tumor limited to one subsite of nasal cavity or ethmoid sinus, with or without bony invasion",
    "cT2": "Tumor involves two subsites in a single site or extends to involve an adjacent site within the nasoethmoidal complex, with or without bony invasion",
    "cT3": "Tumor extends to involve the medial wall or floor of the orbit, maxillary sinus, palate, or cribriform plate",
    "cT4a": "Moderately advanced local disease - tumor involves anterior orbital contents, skin of nose or cheek, minimal extension to anterior cranial fossa, pterygoid plates, sphenoid or frontal sinuses",
    "cT4b": "Very advanced local disease - tumor involves orbital apex, dura, brain, middle cranial fossa, cranial nerves other than V2, nasopharynx, or clivus",
}

N_CATEGORIES = {
    "cNX": "Regional lymph nodes cannot be assessed",
    "cN0": "No regional lymph node metastasis",
    "cN1": "Metastasis in a single ipsilateral lymph node, ≤3 cm in greatest dimension",
    "cN2a": "Metastasis in a single ipsilateral lymph node >3 cm but ≤6 cm",
    "cN2b": "Metastasis in multiple ipsilateral lymph nodes, none >6 cm",
    "cN2c": "Metastasis in bilateral or contralateral lymph nodes, none >6 cm",
    "cN3": "Metastasis in a lymph node >6 cm in greatest dimension",
}

M_CATEGORIES = {
    "cM0": "No distant metastasis",
    "cM1": "Distant metastasis present",
}


def determine_clinical_t(findings: dict) -> str:
    """
    Determine clinical T category based on EHR clinical findings.
    
    Assesses primary tumor extent from endoscopy, CT, MRI, and PET findings.
    """
    # Check for no evidence of primary tumor (unknown primary scenario)
    if findings.get("no_primary_identified", False):
        if not findings.get("tumor_subsite_involved", False) and not findings.get("any_sinus_mass", False):
            return "cT0"
    
    # Check for carcinoma in situ
    if findings.get("carcinoma_in_situ", False):
        return "cTis"
    
    # Assess local invasion extent
    very_advanced = [
        "orbital_apex_invasion",
        "dural_invasion",
        "brain_invasion",
        "middle_cranial_fossa_invasion",
        "cranial_nerve_invasion_beyond_V2",
        "nasopharyngeal_invasion",
        "clivus_invasion",
    ]
    for key in very_advanced:
        if findings.get(key, False):
            return "cT4b"
    
    moderately_advanced = [
        "anterior_orbital_contents_invasion",
        "skin_of_nose_or_cheek_invasion",
        "minimal_anterior_cranial_fossa_extension",
        "pterygoid_plates_invasion",
        "sphenoid_sinus_invasion",
        "frontal_sinus_invasion",
    ]
    for key in moderately_advanced:
        if findings.get(key, False):
            return "cT4a"
    
    t3_features = [
        "medial_orbital_wall_invasion",
        "orbital_floor_invasion",
        "maxillary_sinus_invasion",
        "palate_invasion",
        "cribriform_plate_invasion",
    ]
    for key in t3_features:
        if findings.get(key, False):
            return "cT3"
    
    # T2: involves two subsites or extends to adjacent site within nasoethmoidal complex
    if findings.get("two_subsites_involved", False) or findings.get("adjacent_site_extension", False):
        return "cT2"
    
    # T1: limited to one subsite with or without bony invasion
    if findings.get("tumor_subsite_involved", False):
        return "cT1"
    
    # If tumor cannot be assessed
    return "cTX"


def determine_clinical_n(findings: dict) -> str:
    """
    Determine clinical N category based on EHR clinical findings.
    
    Assesses regional cervical lymph node involvement from clinical exam and imaging.
    """
    # Node measurements and laterality
    largest_node_cm = findings.get("largest_node_cm", 0.0)
    ipsilateral_nodes = findings.get("ipsilateral_positive_nodes", 0)
    contralateral_nodes = findings.get("contralateral_positive_nodes", 0)
    bilateral_nodes = findings.get("bilateral_positive_nodes", False)
    
    # No regional lymph node metastasis
    if largest_node_cm == 0 and ipsilateral_nodes == 0 and contralateral_nodes == 0:
        return "cN0"
    
    # N3: any node >6 cm
    if largest_node_cm > 6:
        return "cN3"
    
    # N2c: bilateral or contralateral nodes, none >6 cm
    if bilateral_nodes or contralateral_nodes > 0:
        return "cN2c"
    
    # N2b: multiple ipsilateral nodes, none >6 cm
    if ipsilateral_nodes > 1 and largest_node_cm <= 6:
        return "cN2b"
    
    # N2a: single ipsilateral node >3 cm but ≤6 cm
    if ipsilateral_nodes == 1 and 3 < largest_node_cm <= 6:
        return "cN2a"
    
    # N1: single ipsilateral node ≤3 cm
    if ipsilateral_nodes >= 1 and largest_node_cm <= 3:
        return "cN1"
    
    return "cNX"


def determine_clinical_m(findings: dict) -> str:
    """
    Determine clinical M category based on EHR clinical findings.
    
    Assesses distant metastasis from imaging (PET/CT, CT chest/abdomen).
    """
    if findings.get("distant_metastasis", False):
        return "cM1"
    return "cM0"


def assign_stage_group(cT: str, cN: str, cM: str) -> str:
    """
    Assign AJCC 2017 clinical stage group for nasal cavity and ethmoid sinus cancer.
    
    Stage Group Table:
    - Stage 0:  Tis, N0, M0
    - Stage I:  T1, N0, M0
    - Stage II: T2, N0, M0
    - Stage III: T3, N0, M0 OR T1-T3, N1, M0
    - Stage IVA: T1-T3, N2, M0 OR T4a, N0-N2, M0
    - Stage IVB: T4b, Any N, M0 OR Any T, N3, M0
    - Stage IVC: Any T, Any N, M1
    """
    if cM == "cM1":
        return "IVC"
    
    # Extract numeric part of T and N for easier comparison
    t_num = _extract_t_number(cT)
    n_num = _extract_n_number(cN)
    
    if t_num is None or n_num is None:
        return "Unknown"
    
    # T4b
    if cT == "cT4b":
        return "IVB"
    
    # N3
    if cN == "cN3":
        return "IVB"
    
    # T4a with N0-N2
    if cT == "cT4a":
        return "IVA"
    
    # T1-T3 with N2 (includes N2a, N2b, N2c)
    if t_num <= 3 and cN in ("cN2", "cN2a", "cN2b", "cN2c"):
        return "IVA"
    
    # T1-T3 with N1
    if t_num <= 3 and cN == "cN1":
        return "III"
    
    # T3 with N0
    if cT == "cT3" and cN == "cN0":
        return "III"
    
    # T2 with N0
    if cT == "cT2" and cN == "cN0":
        return "II"
    
    # T1 with N0
    if cT == "cT1" and cN == "cN0":
        return "I"
    
    # Tis with N0
    if cT == "cTis" and cN == "cN0":
        return "0"
    
    return "Unknown"


def _extract_t_number(cT: str):
    """Extract numeric value from cT category for comparison."""
    t_map = {
        "cTis": 0, "cT0": -1, "cTX": None,
        "cT1": 1, "cT2": 2, "cT3": 3, "cT4a": 4, "cT4b": 4,
    }
    return t_map.get(cT)


def _extract_n_number(cN: str):
    """Extract numeric value from cN category for comparison."""
    n_map = {
        "cNX": None, "cN0": 0,
        "cN1": 1, "cN2a": 2, "cN2b": 2, "cN2c": 2, "cN3": 3,
    }
    return n_map.get(cN)


async def fetch_patient_data(patient_id: str) -> dict:
    """
    Fetch relevant patient data from EHR database using MCP tools.
    
    Queries admission records, examination reports, and diagnostic records
    to extract clinical findings relevant to sinonasal cancer staging.
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Query admission record for clinical findings
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT chief_complaints, present_illness, physical_examination, 
                       accessory_examination, initial_diagnosis, admission_diagnosis
                FROM admission_record 
                WHERE patient_id = '{patient_id}' 
                LIMIT 1
                """
            }
        )
        
        # Query examination reports for imaging and endoscopy findings
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion
                FROM examination_report 
                WHERE patient_id = '{patient_id}' 
                ORDER BY exam_time DESC
                """
            }
        )
        
        # Parse results
        admission_data = json.loads(admission_result) if isinstance(admission_result, str) else admission_result
        exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
        
        return {
            "admission": admission_data,
            "exams": exam_data
        }
    finally:
        await manager.cleanup()


def _extract_rows(raw_data) -> list:
    """
    Robustly extract row dicts from MCP SQL query results.
    
    Handles multiple possible formats:
    - List of dicts with 'result' key: [{"sql_id": 0, "result": [...]}]
    - Direct list of row dicts: [{...}, {...}]
    - JSON string of either format
    """
    if isinstance(raw_data, str):
        try:
            raw_data = json.loads(raw_data)
        except (json.JSONDecodeError, TypeError):
            return []
    
    if isinstance(raw_data, list):
        if len(raw_data) == 0:
            return []
        # Check if it's the [{"sql_id": ..., "result": [...]}] format
        if isinstance(raw_data[0], dict) and "result" in raw_data[0]:
            all_rows = []
            for item in raw_data:
                result = item.get("result", [])
                if isinstance(result, list):
                    all_rows.extend(result)
            return all_rows
        # Check if it's directly a list of row dicts
        if isinstance(raw_data[0], dict) and ("exam_findings" in raw_data[0] or "accessory_examination" in raw_data[0] or "chief_complaints" in raw_data[0]):
            return raw_data
        # Otherwise try to treat each element as a row
        return raw_data
    
    if isinstance(raw_data, dict):
        if "result" in raw_data:
            return raw_data["result"] if isinstance(raw_data["result"], list) else []
    
    return []


def parse_clinical_findings(patient_data: dict) -> dict:
    """
    Parse patient EHR data into structured clinical findings
    relevant to sinonasal cancer staging.
    
    Extracts information about:
    - Primary tumor extent (T)
    - Regional lymph node involvement (N)
    - Distant metastasis (M)
    """
    findings = {
        # Primary tumor features
        "no_primary_identified": False,
        "tumor_subsite_involved": False,
        "two_subsites_involved": False,
        "adjacent_site_extension": False,
        "bony_invasion": False,
        "medial_orbital_wall_invasion": False,
        "orbital_floor_invasion": False,
        "maxillary_sinus_invasion": False,
        "palate_invasion": False,
        "cribriform_plate_invasion": False,
        "anterior_orbital_contents_invasion": False,
        "skin_of_nose_or_cheek_invasion": False,
        "minimal_anterior_cranial_fossa_extension": False,
        "pterygoid_plates_invasion": False,
        "sphenoid_sinus_invasion": False,
        "frontal_sinus_invasion": False,
        "orbital_apex_invasion": False,
        "dural_invasion": False,
        "brain_invasion": False,
        "middle_cranial_fossa_invasion": False,
        "cranial_nerve_invasion_beyond_V2": False,
        "nasopharyngeal_invasion": False,
        "clivus_invasion": False,
        "carcinoma_in_situ": False,
        "any_sinus_mass": False,
        # Nodal features
        "largest_node_cm": 0.0,
        "ipsilateral_positive_nodes": 0,
        "contralateral_positive_nodes": 0,
        "bilateral_positive_nodes": False,
        # Distant metastasis
        "distant_metastasis": False,
    }
    
    # Parse examination reports
    try:
        exam_rows = _extract_rows(patient_data.get("exams"))
        
        for exam in exam_rows:
            if not isinstance(exam, dict):
                continue
                
            findings_text = str(exam.get("exam_findings", "") or "").lower()
            conclusion_text = str(exam.get("exam_conclusion", "") or "").lower()
            combined_text = findings_text + " " + conclusion_text
            
            if not combined_text.strip():
                continue
            
            # Check for no primary identified in sinonasal region FIRST
            # (must check negated phrases before positive keywords)
            no_primary_phrases = ["no mucosal", "no primary", "no mass", "no discrete mucosal", "without mass", "no lesion", "no tumor"]
            sinonasal_region = ["sinonasal", "nasal cavity", "nasal", "sinus"]
            has_negated_mass = any(phrase in combined_text for phrase in no_primary_phrases)
            if has_negated_mass and any(region in combined_text for region in sinonasal_region):
                findings["no_primary_identified"] = True
            
            # Check for sinonasal primary features - only set positive if NOT negated
            sinonasal_keywords = ["sinonasal", "nasal cavity", "ethmoid", "maxillary sinus", "sphenoid", "frontal sinus"]
            mass_keywords = ["mass", "tumor", "lesion", "carcinoma", "malignancy"]
            has_sinonasal = any(kw in combined_text for kw in sinonasal_keywords)
            has_mass = any(kw in combined_text for kw in mass_keywords)
            if has_sinonasal and has_mass and not has_negated_mass:
                findings["any_sinus_mass"] = True
                findings["tumor_subsite_involved"] = True
            
            # Parse nodal information from CT and PET reports
            exam_type = str(exam.get("exam_type", "") or "").upper()
            if any(t in exam_type for t in ["CT", "PET"]):
                # Extract node sizes - filter out threshold/range values (e.g., "≤6 cm", "<=6 cm", ">3 cm")
                size_matches = re.findall(r'(\d+\.?\d*)\s*cm', combined_text)
                for s_str in size_matches:
                    s_val = float(s_str)
                    # Check context around the match to skip thresholds
                    is_threshold = False
                    for match in re.finditer(re.escape(s_str) + r'\s*cm', combined_text):
                        start = max(0, match.start() - 20)
                        context = combined_text[start:match.end()]
                        if any(sym in context for sym in ['≤', '<=', '>=', '≥']) or \
                           re.search(r'[<>]=?\s*' + re.escape(s_str) + r'\s*cm', context):
                            is_threshold = True
                            break
                    if not is_threshold:
                        findings["largest_node_cm"] = max(findings["largest_node_cm"], s_val)
                
                # Check for bilateral or contralateral nodes - only when explicitly associated with positive findings
                if re.search(r'\bbilateral\b.*(?:node|metastas|adenopath|nodal)', combined_text) or \
                   re.search(r'(?:node|metastas|adenopath|nodal).*\bbilateral\b', combined_text) or \
                   re.search(r'\bcontralateral\b.*(?:node|metastas|adenopath|nodal)', combined_text):
                    findings["bilateral_positive_nodes"] = True
                
                # Check for multiple ipsilateral nodes
                if "multiple" in combined_text and ("ipsilateral" in combined_text or "left" in combined_text or "right" in combined_text or "level" in combined_text):
                    findings["ipsilateral_positive_nodes"] = max(findings["ipsilateral_positive_nodes"], 2)
                elif "nodes" in combined_text and findings["largest_node_cm"] > 0:
                    findings["ipsilateral_positive_nodes"] = max(findings["ipsilateral_positive_nodes"], 2)
                elif "node" in combined_text and findings["largest_node_cm"] > 0:
                    findings["ipsilateral_positive_nodes"] = max(findings["ipsilateral_positive_nodes"], 1)
            
            # Check for distant metastasis from PET/CT
            if "PET" in exam_type:
                # Check for explicit negative statements first
                if re.search(r'no\s+distant\s+(?:hypermetabolic\s+)?(?:metastas|disease)|no\s+(?:hypermetabolic|abnormal)\s+(?:metastas|disease)|no\s+distant\s+metast', combined_text) or 'm0' in combined_text:
                    findings["distant_metastasis"] = False
                elif re.search(r'distant\s+metastas|distant\s+metast|distant\s+disease', combined_text):
                    # Positive mention without negation
                    findings["distant_metastasis"] = True
    
    except Exception as e:
        print(f"Warning: Error parsing exam data: {e}", file=sys.stderr)
    
    # Parse admission record for additional context
    try:
        admission_rows = _extract_rows(patient_data.get("admission"))
        
        for adm in admission_rows:
            if not isinstance(adm, dict):
                continue
                
            accessory = str(adm.get("accessory_examination", "") or "").lower()
            initial_dx = str(adm.get("initial_diagnosis", "") or "").lower()
            present_illness = str(adm.get("present_illness", "") or "").lower()
            combined_adm = accessory + " " + initial_dx + " " + present_illness
            
            # Cross-check nodal findings from admission - filter out threshold values
            size_matches = re.findall(r'(\d+\.?\d*)\s*cm', combined_adm)
            for s_str in size_matches:
                s_val = float(s_str)
                is_threshold = False
                for match in re.finditer(re.escape(s_str) + r'\s*cm', combined_adm):
                    start = max(0, match.start() - 20)
                    context = combined_adm[start:match.end()]
                    if any(sym in context for sym in ['≤', '<=', '>=', '≥']) or \
                       re.search(r'[<>]=?\s*' + re.escape(s_str) + r'\s*cm', context):
                        is_threshold = True
                        break
                if not is_threshold:
                    findings["largest_node_cm"] = max(findings["largest_node_cm"], s_val)
            
            if "multiple" in combined_adm and ("level" in combined_adm or "nodes" in combined_adm or "nodal" in combined_adm):
                findings["ipsilateral_positive_nodes"] = max(findings["ipsilateral_positive_nodes"], 2)
            
            # Cross-check sinonasal primary status - check negated phrases
            no_primary_phrases = ["no mucosal", "no primary", "no mass", "no discrete mucosal", "without mass", "no lesion", "no tumor"]
            sinonasal_region = ["sinonasal", "nasal cavity", "nasal", "sinus"]
            if any(phrase in combined_adm for phrase in no_primary_phrases):
                if any(region in combined_adm for region in sinonasal_region):
                    findings["no_primary_identified"] = True
    
    except Exception as e:
        print(f"Warning: Error parsing admission data: {e}", file=sys.stderr)
    
    return findings


async def calculate_stage(patient_id: str) -> dict:
    """
    Main calculation function.
    
    Fetches patient data from EHR, parses clinical findings,
    and determines the clinical TNM stage group.
    """
    # Fetch patient data
    patient_data = await fetch_patient_data(patient_id)
    
    # Parse clinical findings
    findings = parse_clinical_findings(patient_data)
    
    # Determine cT, cN, cM
    cT = determine_clinical_t(findings)
    cN = determine_clinical_n(findings)
    cM = determine_clinical_m(findings)
    
    # Assign stage group
    stage_group = assign_stage_group(cT, cN, cM)
    
    # Build result
    result = {
        "patient_id": patient_id,
        "calculator": "Nasal Cavity and Ethmoid Sinus Cancer (Clinical) - AJCC 2017",
        "clinical_T": {
            "category": cT,
            "definition": T_CATEGORIES.get(cT, "Unknown"),
        },
        "clinical_N": {
            "category": cN,
            "definition": N_CATEGORIES.get(cN, "Unknown"),
        },
        "clinical_M": {
            "category": cM,
            "definition": M_CATEGORIES.get(cM, "Unknown"),
        },
        "stage_group": stage_group,
        "clinical_findings_summary": {
            "sinonasal_primary_identified": not findings["no_primary_identified"] and (findings["tumor_subsite_involved"] or findings["any_sinus_mass"]),
            "largest_node_cm": findings["largest_node_cm"],
            "ipsilateral_nodes": findings["ipsilateral_positive_nodes"],
            "distant_metastasis": findings["distant_metastasis"],
        },
    }
    
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Nasal Cavity and Ethmoid Sinus Cancer (Clinical) - AJCC 2017 cTNM Staging"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient identifier in the EHR database"
    )
    args = parser.parse_args()
    
    result = asyncio.run(calculate_stage(args.patient_id))
    
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()