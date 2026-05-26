#!/usr/bin/env python3
"""
Maxillary Sinus Cancer (Clinical) - AJCC 8th Edition Staging Calculator

Determines clinical TNM stage for maxillary sinus carcinoma based on
AJCC Cancer Staging Manual, 8th Edition (2017).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for clinical staging data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnostic records for maxillary sinus related diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND (LOWER(diagnosis_name) LIKE '%maxillary sinus%'
                   OR LOWER(diagnosis_name) LIKE '%maxillary%'
                   OR LOWER(diagnosis_name) LIKE '%paranasal%'
                   OR (LOWER(diagnosis_name) LIKE '%sinus%' AND LOWER(diagnosis_name) NOT LIKE '%pyriform%' AND LOWER(diagnosis_name) NOT LIKE '%hypopharynx%'))
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query examination reports for maxillary sinus findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_site, exam_findings, exam_conclusion,
                   intact_exam_report, summary_note, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (LOWER(exam_site) LIKE '%maxillary%'
                   OR LOWER(exam_site) LIKE '%paranasal%'
                   OR LOWER(exam_site) LIKE '%nasal%'
                   OR LOWER(exam_findings) LIKE '%maxillary%'
                   OR LOWER(exam_conclusion) LIKE '%maxillary%'
                   OR LOWER(exam_findings) LIKE '%posterior fontanelle%'
                   OR LOWER(exam_conclusion) LIKE '%maxillary sinus%'
                   OR LOWER(intact_exam_report) LIKE '%maxillary%')
            ORDER BY report_time DESC
            """
        }
    )

    # Query all diagnostic records for nodal and metastasis info
    all_diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query PET-CT and imaging for metastasis assessment and nodal evaluation
    imaging_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_site, exam_findings, exam_conclusion, summary_note
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (LOWER(exam_type) LIKE '%pet%'
                   OR LOWER(exam_type) LIKE '%ct%'
                   OR LOWER(exam_type) LIKE '%ultrasound%'
                   OR LOWER(exam_type) LIKE '%pathology%'
                   OR LOWER(exam_conclusion) LIKE '%metasta%'
                   OR LOWER(exam_findings) LIKE '%metasta%'
                   OR LOWER(exam_conclusion) LIKE '%m0%'
                   OR LOWER(exam_conclusion) LIKE '%m1%'
                   OR LOWER(exam_findings) LIKE '%node%'
                   OR LOWER(exam_findings) LIKE '%lymph%'
                   OR LOWER(exam_site) LIKE '%neck%'
                   OR LOWER(exam_site) LIKE '%parotid%')
            ORDER BY report_time DESC
            """
        }
    )

    await manager.cleanup()

    # Parse results - handle MCP result format
    def parse_mcp_result(result):
        """Parse MCP query results into a list of row dicts."""
        if isinstance(result, list):
            all_rows = []
            for item in result:
                if isinstance(item, dict) and "result" in item:
                    rows = item["result"]
                    if isinstance(rows, list):
                        all_rows.extend(rows)
                    elif isinstance(rows, dict):
                        all_rows.append(rows)
                elif isinstance(item, dict):
                    all_rows.append(item)
            return all_rows

        if isinstance(result, str):
            try:
                result = json.loads(result)
            except json.JSONDecodeError:
                return []
            # Recurse on parsed result
            return parse_mcp_result(result)

        if isinstance(result, dict):
            if "result" in result:
                rows = result["result"]
                if isinstance(rows, list):
                    return rows
                return [rows]
            return [result]

        return []

    diag_data = parse_mcp_result(diag_result)
    exam_data = parse_mcp_result(exam_result)
    all_diag_data = parse_mcp_result(all_diag_result)
    imaging_data = parse_mcp_result(imaging_result)

    return {
        "maxillary_diagnoses": diag_data,
        "maxillary_exams": exam_data,
        "all_diagnoses": all_diag_data,
        "imaging": imaging_data
    }


def is_maxillary_related(name: str) -> bool:
    """Check if a diagnosis name is related to maxillary sinus."""
    name_lower = name.lower()
    return ("maxillary" in name_lower or
            "paranasal" in name_lower or
            ("sinus" in name_lower and "pyriform" not in name_lower and "hypopharynx" not in name_lower))


def determine_t_category(data: dict) -> tuple:
    """
    Determine clinical T category for maxillary sinus cancer.

    AJCC 8th Edition cT criteria:
    - Tis: Carcinoma in situ
    - T1: Tumor limited to mucosa, no bone erosion
    - T2: Bone erosion/destruction including hard palate or middle meatus
           (except posterior wall or pterygoid plates)
    - T3: Invasion of posterior wall bone, subcutaneous tissues, floor/medial
           orbit, pterygoid fossa, ethmoid sinuses
    - T4a: Invasion of anterior orbital contents, cheek skin, pterygoid plates,
            infratemporal fossa, cribriform plate, sphenoid/frontal sinuses
    - T4b: Invasion of orbital apex, dura, brain, middle cranial fossa,
            cranial nerves (except V2), nasopharynx, clivus
    """
    t_evidence = []

    # Collect all maxillary-related diagnoses from both sources
    maxillary_diags = []
    for diag in data.get("maxillary_diagnoses", []):
        if isinstance(diag, dict):
            name = str(diag.get("diagnosis_name", ""))
            if is_maxillary_related(name):
                maxillary_diags.append(diag)

    for diag in data.get("all_diagnoses", []):
        if isinstance(diag, dict):
            name = str(diag.get("diagnosis_name", ""))
            if is_maxillary_related(name) and diag not in maxillary_diags:
                maxillary_diags.append(diag)

    # Process maxillary-specific diagnoses
    for diag in maxillary_diags:
        name = str(diag.get("diagnosis_name", ""))
        name_lower = name.lower()
        # Check for carcinoma in situ
        if "in situ" in name_lower or "cis" in name_lower or "tis" in name_lower:
            t_evidence.append(f"Carcinoma in situ diagnosed: {name}")
            return "Tis", t_evidence
        # Extract T category from diagnosis name if present
        t_match = re.search(r'[cp]?Tis\b', name, re.IGNORECASE)
        if t_match:
            t_evidence.append(f"T category from diagnosis: Tis ({name})")
            return "Tis", t_evidence
        t_match = re.search(r'[cp]?T([0-4]+[a-z]?)', name, re.IGNORECASE)
        if t_match:
            t_val = t_match.group(1)
            t_evidence.append(f"T category from diagnosis: T{t_val} ({name})")
            return f"T{t_val}", t_evidence

    # Check examination reports for tumor extent
    for exam in data.get("maxillary_exams", []):
        if isinstance(exam, dict):
            findings = str(exam.get("exam_findings", "")).lower()
            conclusion = str(exam.get("exam_conclusion", "")).lower()
            intact = str(exam.get("intact_exam_report", "")).lower()
            combined = findings + " " + conclusion + " " + intact

            # Check for in situ - confirm related to maxillary sinus
            if ("in situ" in combined or "carcinoma in situ" in combined) and "maxillary" in combined:
                t_evidence.append("Carcinoma in situ on endoscopy/pathology for maxillary sinus")
                return "Tis", t_evidence

            # Check for T4b features (most advanced first)
            t4b_keywords = ["orbital apex", "dura", "brain", "middle cranial fossa",
                           "nasopharynx", "clivus", "cranial nerve"]
            for kw in t4b_keywords:
                if kw in combined:
                    t_evidence.append(f"T4b feature: {kw}")
                    return "T4b", t_evidence

            # Check for T4a features
            t4a_keywords = ["anterior orbital", "cheek skin", "pterygoid plate",
                           "infratemporal fossa", "cribriform plate",
                           "sphenoid sinus", "frontal sinus"]
            for kw in t4a_keywords:
                if kw in combined:
                    t_evidence.append(f"T4a feature: {kw}")
                    return "T4a", t_evidence

            # Check for T3 features
            t3_keywords = ["posterior wall", "subcutaneous", "floor of orbit",
                           "medial wall of orbit", "pterygoid fossa",
                           "ethmoid sinus"]
            for kw in t3_keywords:
                if kw in combined:
                    t_evidence.append(f"T3 feature: {kw}")
                    return "T3", t_evidence

            # Check for T2 features
            t2_keywords = ["bone erosion", "bone destruction", "hard palate",
                           "middle nasal meatus"]
            for kw in t2_keywords:
                if kw in combined:
                    t_evidence.append(f"T2 feature: {kw}")
                    return "T2", t_evidence

            # Check for T1 (limited to mucosa)
            t1_keywords = ["limited to mucosa", "confined to mucosa",
                           "mucosal", "superficial mucosal"]
            for kw in t1_keywords:
                if kw in combined:
                    t_evidence.append(f"T1 feature: {kw}")
                    return "T1", t_evidence

    # Check all imaging reports for maxillary sinus findings (not just maxillary-specific exams)
    for exam in data.get("imaging", []):
        if isinstance(exam, dict):
            findings = str(exam.get("exam_findings", "")).lower()
            conclusion = str(exam.get("exam_conclusion", "")).lower()
            combined = findings + " " + conclusion

            # Only proceed if maxillary/sinonasal mentioned
            if "maxillary" not in combined and "sinonasal" not in combined and "sinus" not in combined:
                continue

            # Check for T4b features
            t4b_keywords = ["orbital apex", "dura mater", "brain invasion", "middle cranial fossa",
                           "nasopharynx invasion", "clivus", "cranial nerve"]
            for kw in t4b_keywords:
                if kw in combined and "no " not in combined[:combined.index(kw)-5:combined.index(kw)]:
                    t_evidence.append(f"T4b feature on imaging: {kw}")
                    return "T4b", t_evidence

            # Check for T4a features
            t4a_keywords = ["anterior orbital", "cheek skin", "pterygoid plate",
                           "infratemporal fossa", "cribriform plate",
                           "sphenoid sinus", "frontal sinus"]
            for kw in t4a_keywords:
                if kw in combined:
                    t_evidence.append(f"T4a feature on imaging: {kw}")
                    return "T4a", t_evidence

            # Check for T3 features
            t3_keywords = ["posterior wall of maxillary", "subcutaneous", "floor of orbit",
                           "medial wall of orbit", "pterygoid fossa",
                           "ethmoid sinus"]
            for kw in t3_keywords:
                if kw in combined:
                    t_evidence.append(f"T3 feature on imaging: {kw}")
                    return "T3", t_evidence

            # Check for T2 features
            t2_keywords = ["bone erosion", "bone destruction", "hard palate",
                           "middle nasal meatus", "medial wall erosion", "inferior wall erosion"]
            for kw in t2_keywords:
                if kw in combined:
                    t_evidence.append(f"T2 feature on imaging: {kw}")
                    return "T2", t_evidence

            # Check for T1
            t1_keywords = ["limited to mucosa", "confined to mucosa",
                           "mucosal thickening", "mucosal", "superficial mucosal"]
            for kw in t1_keywords:
                if kw in combined and "maxillary" in combined:
                    t_evidence.append(f"T1 feature on imaging: {kw}")
                    return "T1", t_evidence

    # Check if imaging explicitly states no maxillary sinus mass → T0
    for exam in data.get("imaging", []):
        if isinstance(exam, dict):
            findings = str(exam.get("exam_findings", "")).lower()
            conclusion = str(exam.get("exam_conclusion", "")).lower()
            combined = findings + " " + conclusion

            no_mass_patterns = [
                r"no\s+(?:discrete\s+)?(?:mucosal\s+)?mass.*(?:sinonasal|maxillary|sinus)",
                r"no\s+(?:obvious|visible|evidence\s+of)\s+(?:mass|lesion|tumor).*(?:sinonasal|maxillary)",
                r"(?:sinonasal|maxillary|sinus).*no\s+(?:mass|lesion|tumor|abnormality)"
            ]
            for pat in no_mass_patterns:
                if re.search(pat, combined):
                    t_evidence.append("No maxillary sinus mass identified on imaging → T0")
                    return "T0", t_evidence

    # Check all diagnoses for T0 / cT0
    for diag in data.get("all_diagnoses", []):
        if isinstance(diag, dict):
            name = str(diag.get("diagnosis_name", ""))
            name_lower = name.lower()
            if "ct0" in name_lower or "t0" in name_lower:
                if "no primary" in name_lower or "mucosal" in name_lower or "maxillary" in name_lower:
                    t_evidence.append(f"T0 from diagnosis: {name}")
                    return "T0", t_evidence

    t_evidence.append("Insufficient data to determine T category")
    return "TX", t_evidence


def determine_n_category(data: dict) -> tuple:
    """
    Determine clinical N category for maxillary sinus cancer.

    AJCC 8th Edition cN criteria:
    - N0: No regional lymph node metastasis
    - N1: Single ipsilateral node ≤3 cm
    - N2a: Single ipsilateral node >3 cm but ≤6 cm
    - N2b: Multiple ipsilateral nodes, none >6 cm
    - N2c: Bilateral or contralateral nodes, none >6 cm
    - N3: Any node >6 cm
    """
    n_evidence = []

    # Check maxillary-related diagnoses for nodal status
    for diag in data.get("all_diagnoses", []):
        if isinstance(diag, dict):
            name = str(diag.get("diagnosis_name", ""))
            if is_maxillary_related(name):
                n_match = re.search(r'[cp]?N([0-3][a-z]?)', name, re.IGNORECASE)
                if n_match:
                    n_val = n_match.group(1)
                    n_evidence.append(f"N category from diagnosis: N{n_val} ({name})")
                    return f"N{n_val}", n_evidence

    # Check all diagnoses for any cN staging info (not just maxillary-specific)
    for diag in data.get("all_diagnoses", []):
        if isinstance(diag, dict):
            name = str(diag.get("diagnosis_name", ""))
            name_lower = name.lower()
            n_match = re.search(r'\bcN([0-3][a-z]?)\b', name, re.IGNORECASE)
            if n_match:
                n_val = n_match.group(1)
                n_evidence.append(f"N category from diagnosis: N{n_val} ({name})")
                return f"N{n_val}", n_evidence

    # Check imaging/examination for nodal assessment
    # Collect nodal information from all imaging studies
    has_malignant_nodes = False
    has_bilateral_nodes = False
    has_contralateral_nodes = False
    has_ipsilateral_nodes = False
    multiple_ipsilateral = False
    max_node_size_cm = 0.0

    malignant_keywords = ["malignant", "metastat", "carcinoma", "positive for carcinoma",
                          "suspicious for neoplasm", "adenopathy",
                          "nodal metastas", "lymph node metastas", "fna.*positive"]
    multi_patterns = ["multiple.*node", "nodes", "level ii.*iii", "level ii-iii",
                      "level ii–iii", "level ii/iii", "3 of", "2 of", "4 of",
                      "several node", "numerous node"]

    all_exams = list(data.get("imaging", [])) + list(data.get("maxillary_exams", []))

    for exam in all_exams:
        if isinstance(exam, dict):
            conclusion = str(exam.get("exam_conclusion", "")).lower()
            findings = str(exam.get("exam_findings", "")).lower()
            combined = conclusion + " " + findings

            # Check for malignant/suspicious nodes
            for kw in malignant_keywords:
                if re.search(kw, combined):
                    has_malignant_nodes = True
                    break

            # Check for bilateral/contralateral nodes
            if "bilateral" in combined and ("node" in combined or "lymph" in combined):
                has_bilateral_nodes = True
            if "contralateral" in combined and ("node" in combined or "lymph" in combined):
                has_contralateral_nodes = True

            # Check for ipsilateral nodes
            if ("ipsilateral" in combined or "right" in combined or "left" in combined) and \
               ("node" in combined or "lymph" in combined):
                has_ipsilateral_nodes = True

            # Check for multiple nodes
            for pat in multi_patterns:
                if re.search(pat, combined):
                    multiple_ipsilateral = True
                    break

            # Extract node size
            size_patterns = [
                r'(?:largest|up to|measuring|max|biggest|greatest)\s+(?:~)?(\d+\.?\d*)\s*(cm|mm)',
                r'(\d+\.?\d*)\s*(cm|mm).*?(?:node|lymph)',
                r'(?:node|lymph).*?(\d+\.?\d*)\s*(cm|mm)'
            ]
            for pat in size_patterns:
                size_match = re.search(pat, combined)
                if size_match:
                    val = float(size_match.group(1))
                    unit = size_match.group(2)
                    if unit == "mm":
                        val = val / 10.0
                    if val > max_node_size_cm:
                        max_node_size_cm = val

    # If no malignant nodes found, check for explicit "no nodes" statements
    if not has_malignant_nodes:
        for exam in data.get("imaging", []):
            if isinstance(exam, dict):
                conclusion = str(exam.get("exam_conclusion", "")).lower()
                findings = str(exam.get("exam_findings", "")).lower()
                combined = conclusion + " " + findings
                if ("no" in combined or "without" in combined or "absent" in combined) and \
                   ("node" in combined or "adenopathy" in combined or "lymphadenopathy" in combined or "lymph" in combined):
                    n_evidence.append("No nodal involvement on imaging")
                    return "N0", n_evidence

    # Determine N category based on collected evidence
    if max_node_size_cm > 6.0:
        n_evidence.append(f"Node >6 cm ({max_node_size_cm} cm) → N3")
        return "N3", n_evidence

    if has_bilateral_nodes or has_contralateral_nodes:
        n_evidence.append(f"Bilateral/contralateral nodes, none >6 cm → N2c")
        return "N2c", n_evidence

    if multiple_ipsilateral and max_node_size_cm <= 6.0:
        n_evidence.append(f"Multiple ipsilateral nodes, largest {max_node_size_cm} cm (≤6 cm) → N2b")
        return "N2b", n_evidence

    if has_malignant_nodes or has_ipsilateral_nodes:
        if max_node_size_cm > 3.0 and max_node_size_cm <= 6.0:
            n_evidence.append(f"Single ipsilateral node >3 cm but ≤6 cm ({max_node_size_cm} cm) → N2a")
            return "N2a", n_evidence
        elif max_node_size_cm > 0 and max_node_size_cm <= 3.0:
            n_evidence.append(f"Single ipsilateral node ≤3 cm ({max_node_size_cm} cm) → N1")
            return "N1", n_evidence
        else:
            if multiple_ipsilateral:
                n_evidence.append("Multiple malignant ipsilateral nodes, size not fully quantified → N2b")
                return "N2b", n_evidence
            n_evidence.append("Malignant ipsilateral node(s) present, size not fully quantified → N1 (minimum)")
            return "N1", n_evidence

    # Default: no nodal involvement found in records
    n_evidence.append("No evidence of regional nodal metastasis for maxillary sinus primary")
    return "N0", n_evidence


def determine_m_category(data: dict) -> tuple:
    """
    Determine clinical M category for maxillary sinus cancer.

    - M0: No distant metastasis
    - M1: Distant metastasis present
    """
    m_evidence = []

    # Check maxillary-related diagnoses for M status
    for diag in data.get("all_diagnoses", []):
        if isinstance(diag, dict):
            name = str(diag.get("diagnosis_name", ""))
            if is_maxillary_related(name):
                m_match = re.search(r'[cp]?M([0-1])', name, re.IGNORECASE)
                if m_match:
                    m_val = m_match.group(1)
                    m_evidence.append(f"M category from diagnosis: M{m_val} ({name})")
                    return f"M{m_val}", m_evidence

    # Check imaging for distant metastasis
    for exam in data.get("imaging", []):
        if isinstance(exam, dict):
            conclusion = str(exam.get("exam_conclusion", "")).lower()
            findings = str(exam.get("exam_findings", "")).lower()
            summary = str(exam.get("summary_note", "")).lower()
            combined = conclusion + " " + findings + " " + summary

            if "distant metast" in combined or "m1" in combined:
                m_evidence.append("Distant metastasis identified")
                return "M1", m_evidence

            if "no distant" in combined or "m0" in combined or "no evidence" in combined:
                m_evidence.append("No distant metastasis on imaging")
                return "M0", m_evidence

    # Default
    m_evidence.append("No evidence of distant metastasis")
    return "M0", m_evidence


def determine_stage_group(t: str, n: str, m: str) -> str:
    """
    Determine overall AJCC stage group based on T, N, M categories.

    Stage 0:  Tis, N0, M0
    Stage I:  T1, N0, M0
    Stage II: T2, N0, M0
    Stage III: T3, N0, M0 OR T1-T3, N1, M0
    Stage IVA: T4a, N0-N1, M0 OR T1-T4a, N2, M0
    Stage IVB: T4b, any N, M0 OR any T, N3, M0
    Stage IVC: any T, any N, M1
    """
    # M1 always Stage IVC
    if m == "M1":
        return "Stage IVC"

    # Parse N for numeric comparison
    n_num = 0
    n_sub = ""
    n_match = re.match(r'N([0-3])([a-z]?)', n)
    if n_match:
        n_num = int(n_match.group(1))
        n_sub = n_match.group(2)

    # Stage 0
    if t == "Tis" and n_num == 0:
        return "Stage 0"

    # Stage I
    if t == "T1" and n_num == 0:
        return "Stage I"

    # Stage II
    if t == "T2" and n_num == 0:
        return "Stage II"

    # Stage III
    if t == "T3" and n_num == 0:
        return "Stage III"
    if t in ["T0", "T1", "T2", "T3"] and n_num == 1:
        return "Stage III"

    # Stage IVB - very advanced
    if t == "T4b":
        return "Stage IVB"
    if n_num == 3:
        return "Stage IVB"

    # Stage IVA - moderately advanced
    if t == "T4a" and n_num <= 1:
        return "Stage IVA"
    if t in ["T0", "T1", "T2", "T3", "T4a"] and n_num == 2:
        return "Stage IVA"

    # T0 with N0 is an unusual scenario (occult primary without nodes)
    if t == "T0" and n_num == 0:
        return "Stage Unknown (T0 N0 - no identifiable primary or nodal disease)"

    # Fallback
    if t == "TX":
        return "Stage Unknown"

    return "Stage Unknown"


async def calculate(patient_id: str):
    """Main calculation function."""
    print('=' * 60)
    print("Maxillary Sinus Cancer (Clinical) - AJCC 8th Edition")
    print(f"Patient ID: {patient_id}")
    print('=' * 60)

    # Step 1: Query patient data
    print("\n[Step 1] Querying EHR data...")
    data = await query_patient_data(patient_id)

    # Debug: print raw data
    print(f"  Maxillary diagnoses found: {len(data.get('maxillary_diagnoses', []))}")
    for d in data.get('maxillary_diagnoses', []):
        if isinstance(d, dict):
            print(f"    - {d.get('diagnosis_name', 'N/A')}")
    print(f"  Maxillary exams found: {len(data.get('maxillary_exams', []))}")
    print(f"  All diagnoses found: {len(data.get('all_diagnoses', []))}")
    for d in data.get('all_diagnoses', []):
        if isinstance(d, dict):
            print(f"    - {d.get('diagnosis_name', 'N/A')}")

    # Step 2: Determine cT category
    print("\n[Step 2] Determining clinical T category...")
    cT, t_evidence = determine_t_category(data)
    print(f"  cT Category: {cT}")
    for e in t_evidence:
        print(f"    - {e}")

    # Step 3: Determine cN category
    print("\n[Step 3] Determining clinical N category...")
    cN, n_evidence = determine_n_category(data)
    print(f"  cN Category: {cN}")
    for e in n_evidence:
        print(f"    - {e}")

    # Step 4: Determine cM category
    print("\n[Step 4] Determining clinical M category...")
    cM, m_evidence = determine_m_category(data)
    print(f"  cM Category: {cM}")
    for e in m_evidence:
        print(f"    - {e}")

    # Step 5: Determine stage group
    print("\n[Step 5] Determining overall stage group...")
    stage = determine_stage_group(cT, cN, cM)
    print(f"  Stage Group: {stage}")

    # Summary
    print('\n' + '=' * 60)
    print("RESULTS SUMMARY")
    print('=' * 60)
    print(f"  Clinical T Category:  {cT}")
    print(f"  Clinical N Category:  {cN}")
    print(f"  Clinical M Category:  {cM}")
    print(f"  Overall Stage Group:  {stage}")
    print(f"  Clinical Stage:       c{cT} c{cN} c{cM} ({stage})")
    print('=' * 60)

    return {
        "patient_id": patient_id,
        "cT_category": cT,
        "cN_category": cN,
        "cM_category": cM,
        "stage_group": stage
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Maxillary Sinus Cancer (Clinical) AJCC 8th Edition Staging Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate(args.patient_id))
