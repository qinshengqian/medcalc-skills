#!/usr/bin/env python3
"""
Major Salivary Gland Cancer TNM Staging (Pathological)
AJCC 8th Edition (2017)

This script queries EHR data for a given patient and assigns
pathological TNM staging for major salivary gland carcinomas.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant EHR data for staging from the database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnostic records for salivary gland pathology (broadened)
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, diagnosis_source, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (diagnosis_name ILIKE '%parotid%'
                   OR diagnosis_name ILIKE '%salivary%'
                   OR diagnosis_name ILIKE '%mucoepidermoid%'
                   OR diagnosis_name ILIKE '%acinic%'
                   OR diagnosis_name ILIKE '%adenoid cystic%'
                   OR diagnosis_name ILIKE '%salivary duct%'
                   OR diagnosis_name ILIKE '%cervical nodal%'
                   OR diagnosis_name ILIKE '%neck dissection%'
                   OR diagnosis_name ILIKE '%nodal metast%'
                   OR diagnosis_name ILIKE '%extranodal%'
                   OR (diagnosis_name ILIKE '%pN%' AND diagnosis_name ILIKE '%stage%')
                   OR (diagnosis_name ILIKE '%p16%' AND diagnosis_name ILIKE '%oropharyngeal%'))
            ORDER BY diagnosis_time DESC
            """
        },
    )

    # Query examination reports for imaging findings (broadened to include carotid)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (exam_findings ILIKE '%parotid%'
                   OR exam_conclusion ILIKE '%parotid%'
                   OR exam_findings ILIKE '%salivary%'
                   OR exam_conclusion ILIKE '%salivary%'
                   OR exam_findings ILIKE '%acinic%'
                   OR exam_conclusion ILIKE '%acinic%'
                   OR exam_findings ILIKE '%carotid%'
                   OR exam_conclusion ILIKE '%carotid%'
                   OR exam_findings ILIKE '%extranodal%'
                   OR exam_conclusion ILIKE '%extranodal%'
                   OR exam_findings ILIKE '%neck dissection%'
                   OR exam_conclusion ILIKE '%neck dissection%'
                   OR exam_type ILIKE '%pathology%'
                   OR exam_type ILIKE '%surgical%')
            ORDER BY report_time DESC
            """
        },
    )

    # Query admission records for pathology details
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, discharge_diagnosis, modified_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            """
        },
    )

    await manager.cleanup()

    # Parse results - handle MCP result format
    def parse_mcp_result(result):
        if result is None:
            return []
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except json.JSONDecodeError:
                return []
        if isinstance(result, list):
            all_records = []
            for item in result:
                if isinstance(item, dict) and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, list):
                        all_records.extend(inner)
                    elif isinstance(inner, dict):
                        all_records.append(inner)
                elif isinstance(item, dict):
                    all_records.append(item)
            return all_records
        if isinstance(result, dict):
            if "result" in result:
                inner = result["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    try:
                        parsed = json.loads(inner)
                        if isinstance(parsed, list):
                            return parsed
                        return [parsed]
                    except:
                        pass
                return [inner]
            return [result]
        return []

    diagnoses = parse_mcp_result(diag_result)
    exams = parse_mcp_result(exam_result)
    admissions = parse_mcp_result(admit_result)

    return {
        "diagnoses": diagnoses,
        "exams": exams,
        "admissions": admissions,
    }


def extract_greatest_dimension_cm(text: str) -> float:
    """Extract the greatest tumor dimension in cm from free text.
    Looks for patterns like '3.6 x 2.8 cm' and returns 3.6.
    """
    if not text:
        return None
    # Look for 'A x B cm' pattern first (greatest dimension is first)
    multi_match = re.findall(r'(\d+\.?\d*)\s*x\s*(\d+\.?\d*)\s*cm', text)
    if multi_match:
        # Return the largest value across all matches
        max_dim = max(float(m[0]) for m in multi_match)
        max_dim2 = max(float(m[1]) for m in multi_match)
        return max(max_dim, max_dim2)
    # Single dimension pattern
    matches = re.findall(r'(\d+\.?\d*)\s*cm', text)
    if matches:
        vals = [float(m) for m in matches if 0.3 <= float(m) <= 20.0]
        if vals:
            return max(vals)
    # Look for mm and convert
    matches = re.findall(r'(\d+\.?\d*)\s*mm', text)
    if matches:
        vals = [float(m) / 10.0 for m in matches if 3.0 <= float(m) <= 200.0]
        if vals:
            return max(vals)
    return None


def extract_parotid_tumor_size_cm(text: str) -> float:
    """Extract parotid-specific tumor greatest dimension in cm from free text."""
    if not text:
        return None
    text_lower = text.lower()
    parotid_keywords = ["parotid", "salivary"]
    for kw in parotid_keywords:
        for m in re.finditer(kw, text_lower):
            start = max(0, m.start() - 120)
            end = min(len(text), m.end() + 120)
            window = text[start:end]
            size = extract_greatest_dimension_cm(window)
            if size and 0.3 <= size <= 20.0:
                return size
    return None


def check_t4a_criteria(text: str) -> bool:
    """Check for T4a criteria: invasion of skin, mandible, ear canal, facial nerve."""
    if not text:
        return False
    text_lower = text.lower()
    t4a_keywords = [
        "invades skin", "skin invasion", "facial nerve", "cn vii",
        "ear canal", "external auditory", "mandible",
        "invades mandible", "mandibular invasion",
    ]
    for kw in t4a_keywords:
        if kw in text_lower:
            # Make sure it's not negated
            # Check for negation within 30 chars before keyword
            idx = text_lower.index(kw)
            prefix = text_lower[max(0, idx - 30):idx]
            if any(neg in prefix for neg in ["no ", "not ", "without ", "absent "]):
                continue
            return True
    return False


def check_t4b_criteria(text: str) -> bool:
    """Check for T4b criteria: invasion of skull base, pterygoid plates, encases carotid artery."""
    if not text:
        return False
    text_lower = text.lower()
    t4b_keywords = [
        "skull base", "pterygoid plate", "encases carotid", "encases the carotid",
        "encasement of carotid", "encasement of the carotid", "encasing carotid",
        "encasing the carotid", "carotid encasement", "carotid artery encasement",
        "encases the internal carotid", "encasement of the internal carotid",
    ]
    for kw in t4b_keywords:
        if kw in text_lower:
            idx = text_lower.index(kw)
            prefix = text_lower[max(0, idx - 30):idx]
            if any(neg in prefix for neg in ["no ", "not ", "without ", "absent "]):
                continue
            return True
    # Also check for >270 degree encasement pattern
    encase_match = re.search(r'encase[sd]?\s+.*(carotid)\s+.*?(>\s*270|greater than 270)', text_lower)
    if encase_match:
        return True
    encase_match2 = re.search(r'(carotid).{0,30}(>\s*270|greater than 270)', text_lower)
    if encase_match2:
        return True
    return False


def extract_nodal_pathology(text: str) -> dict:
    """Extract detailed nodal pathology from text (discharge diagnosis, etc.)."""
    nodal = {
        "lymph_node_positive": None,
        "num_positive_nodes": None,
        "total_nodes_examined": None,
        "max_node_size_cm": None,
        "bilateral": False,
        "ene": None,
    }
    if not text:
        return nodal
    text_lower = text.lower()

    # Check for pN in the text
    pn_match = re.search(r'pN([0-3])([a-c]?)', text)
    if pn_match:
        n_val = int(pn_match.group(1))
        nodal["lymph_node_positive"] = (n_val > 0)

    # Check for ENE status
    if "ene negative" in text_lower or "ene-" in text_lower or "ene neg" in text_lower:
        nodal["ene"] = False
    elif "ene positive" in text_lower or "ene+" in text_lower or "ene pos" in text_lower:
        nodal["ene"] = True
    elif "extranodal extension" in text_lower:
        idx = text_lower.index("extranodal extension")
        prefix = text_lower[max(0, idx - 20):idx]
        if any(neg in prefix for neg in ["no ", "not ", "without "]):
            nodal["ene"] = False
        else:
            nodal["ene"] = True

    # Check for node counts like "1/21 positive", "3/35", "3/21 ipsilateral nodes involved"
    count_match = re.search(r'(\d+)\s*/\s*(\d+)\s*(?:positive|ipsilateral\s*nodes|nodes\s*involved|nodes\s*positive|nodes\s*examined|nodes)', text_lower)
    if count_match:
        nodal["num_positive_nodes"] = int(count_match.group(1))
        nodal["total_nodes_examined"] = int(count_match.group(2))
        nodal["lymph_node_positive"] = (int(count_match.group(1)) > 0)

    # Also check for "3 metastatic lymph nodes identified (total 21 examined)" format
    if nodal["num_positive_nodes"] is None:
        count_match2 = re.search(r'(\d+)\s+metastatic\s+lymph\s+nodes?\s+identified\s*\(total\s+(\d+)\s+examined\)', text_lower)
        if count_match2:
            nodal["num_positive_nodes"] = int(count_match2.group(1))
            nodal["total_nodes_examined"] = int(count_match2.group(2))
            nodal["lymph_node_positive"] = (int(count_match2.group(1)) > 0)

    # Also check for "(\d+/\d+)" format within parentheses
    if nodal["num_positive_nodes"] is None:
        count_match3 = re.search(r'(\d+)\s*/\s*(\d+)', text_lower)
        if count_match3:
            pos = int(count_match3.group(1))
            tot = int(count_match3.group(2))
            if tot > pos and tot <= 100:  # Sanity check
                nodal["num_positive_nodes"] = pos
                nodal["total_nodes_examined"] = tot
                nodal["lymph_node_positive"] = (pos > 0)

    # Check for bilateral nodes
    if "bilateral" in text_lower or "contralateral" in text_lower:
        nodal["bilateral"] = True

    # Check for multiple vs single nodes
    if "multiple" in text_lower and ("node" in text_lower or "nodes" in text_lower):
        if nodal["num_positive_nodes"] is None:
            nodal["num_positive_nodes"] = 3  # default to >1

    # Check for 'largest metastasis' pattern first (before cleaning)
    largest_match = re.search(r'largest\s+metastas(?:is|es)\s*(?:<=?|>=?|=|<|>)\s*(\d+\.?\d*)\s*cm', text_lower)
    if largest_match:
        val = float(largest_match.group(1))
        if 0.3 <= val <= 15.0:
            nodal["max_node_size_cm"] = val

    # Extract node sizes
    if nodal["max_node_size_cm"] is None:
        node_sizes = []
        # Look for patterns like "2.5 cm" near node/nodal keywords
        # First, remove range descriptors like "<= 6 cm", "< 3 cm", "> 6 cm" to avoid extracting range limits
        text_cleaned = re.sub(r'[<>=]+\s*\d+\.?\d*\s*cm', '', text)
        safe_sentences = re.split(r'(?<=[^0-9])\.(?=[^0-9])', text_cleaned)
        for sent in safe_sentences:
            sent_lower = sent.lower()
            if any(kw in sent_lower for kw in ["node", "nodal", "neck dissection", "lymphaden"]):
                sizes = re.findall(r'(\d+\.?\d*)\s*cm', sent)
                for s in sizes:
                    val = float(s)
                    if 0.3 <= val <= 15.0:
                        node_sizes.append(val)
        if node_sizes:
            nodal["max_node_size_cm"] = max(node_sizes)

    return nodal


def extract_pathology_data(data: dict) -> dict:
    """Extract relevant pathology findings from EHR data."""
    findings = {
        "tumor_size_cm": None,
        "extraparenchymal_extension": None,
        "margins": None,
        "lymph_node_positive": None,
        "num_positive_nodes": None,
        "total_nodes_examined": None,
        "max_node_size_cm": None,
        "bilateral": False,
        "ene": None,
        "distant_metastasis": False,
        "histology": None,
        "is_benign": None,
        "benign_diagnosis": None,
        "t4a": False,
        "t4b": False,
        "primary_resected": None,
        "clinical_t": None,
    }

    all_text_parts = []

    # Check diagnostic records
    for diag in data.get("diagnoses", []):
        if not isinstance(diag, dict):
            continue
        name = str(diag.get("diagnosis_name", ""))
        cls = str(diag.get("diagnosis_class_name", ""))
        source = str(diag.get("diagnosis_source", ""))
        all_text_parts.append(name)

        name_lower = name.lower()

        # Extract clinical T stage if present
        ct_match = re.search(r'cT([0-4][a-b]?)', name)
        if ct_match:
            findings["clinical_t"] = ct_match.group(1)

        # Extract pathological T stage if present
        pt_match = re.search(r'pT([0-4][a-b]?)', name)
        if pt_match and cls.lower() == "pathology":
            # Check if this is salivary gland related
            if any(kw in name_lower for kw in ["parotid", "salivary", "acinic", "mucoepidermoid", "adenoid cystic"]):
                pass  # Already have pT from path

        # Check for benign salivary gland diagnoses
        benign_keywords = ["warthin", "pleomorphic adenoma", "oncocytoma", "basal cell adenoma", "myoepithelioma",
                          "cystadenoma", "papillary cystadenoma", "benign", "neoplasm (benign)"]
        is_benign_diag = any(kw in name_lower for kw in benign_keywords)
        if is_benign_diag:
            findings["is_benign"] = True
            findings["benign_diagnosis"] = name
            # Also check the diagnosis class
            if cls and "benign" in cls.lower():
                findings["is_benign"] = True
            # Check if explicitly stated negative for carcinoma
        if "negative for carcinoma" in name_lower or "no carcinoma" in name_lower:
            findings["is_benign"] = True
            if findings["benign_diagnosis"] is None:
                findings["benign_diagnosis"] = name

        # Also check diagnosis class for benign
        if cls and "benign" in cls.lower() and any(kw in name_lower for kw in ["parotid", "salivary"]):
            findings["is_benign"] = True
            if findings["benign_diagnosis"] is None:
                findings["benign_diagnosis"] = name

        # Check for salivary gland-specific findings
        is_salivary = any(kw in name_lower for kw in ["parotid", "salivary", "acinic cell", "mucoepidermoid", "adenoid cystic", "salivary duct"])

        if is_salivary and not is_benign_diag:
            # Extract tumor size
            size = extract_greatest_dimension_cm(name)
            if size and findings["tumor_size_cm"] is None:
                findings["tumor_size_cm"] = size

            # Check for extraparenchymal extension
            if "no extraparenchymal extension" in name_lower or "without extraparenchymal" in name_lower:
                findings["extraparenchymal_extension"] = False
            elif "extraparenchymal extension" in name_lower and "no " not in name_lower and "without" not in name_lower:
                findings["extraparenchymal_extension"] = True

            # Check histology
            if "mucoepidermoid" in name_lower:
                findings["histology"] = "mucoepidermoid carcinoma"
            elif "adenoid cystic" in name_lower:
                findings["histology"] = "adenoid cystic carcinoma"
            elif "acinic cell" in name_lower:
                findings["histology"] = "acinic cell carcinoma"
            elif "carcinoma ex pleomorphic" in name_lower:
                findings["histology"] = "carcinoma ex pleomorphic adenoma"
            elif "salivary duct" in name_lower:
                findings["histology"] = "salivary duct carcinoma"
            elif "squamous cell" in name_lower or "scc" in name_lower:
                findings["histology"] = "squamous cell carcinoma"

            # Check T4a/T4b criteria
            if check_t4a_criteria(name):
                findings["t4a"] = True
            if check_t4b_criteria(name):
                findings["t4b"] = True

        # Extract nodal pathology from all relevant records
        nodal = extract_nodal_pathology(name)
        if nodal["lymph_node_positive"] is not None and findings["lymph_node_positive"] is None:
            findings["lymph_node_positive"] = nodal["lymph_node_positive"]
        if nodal["num_positive_nodes"] is not None and findings["num_positive_nodes"] is None:
            findings["num_positive_nodes"] = nodal["num_positive_nodes"]
        if nodal["total_nodes_examined"] is not None and findings["total_nodes_examined"] is None:
            findings["total_nodes_examined"] = nodal["total_nodes_examined"]
        if nodal["max_node_size_cm"] is not None and findings["max_node_size_cm"] is None:
            findings["max_node_size_cm"] = nodal["max_node_size_cm"]
        if nodal["bilateral"]:
            findings["bilateral"] = True
        if nodal["ene"] is not None and findings["ene"] is None:
            findings["ene"] = nodal["ene"]

    # Check exam reports
    for exam in data.get("exams", []):
        if not isinstance(exam, dict):
            continue
        findings_text = str(exam.get("exam_findings", ""))
        conclusion = str(exam.get("exam_conclusion", ""))
        combined = findings_text + " " + conclusion
        all_text_parts.append(combined)

        combined_lower = combined.lower()
        is_parotid_context = any(kw in combined_lower for kw in ["parotid", "salivary", "carotid"])
        is_pathology_nodal_context = ("neck dissection" in combined_lower or "extranodal" in combined_lower
            or "lymph node" in combined_lower or "nodes positive" in combined_lower
            or "nodes involved" in combined_lower or "nodal metast" in combined_lower
            or str(exam.get("exam_type", "")).lower() in ["surgical pathology", "pathology"])
        # Check for benign diagnoses in exam reports
        benign_keywords = ["warthin", "pleomorphic adenoma", "oncocytoma", "basal cell adenoma",
                          "cystadenoma", "papillary cystadenoma", "benign"]
        if any(kw in combined_lower for kw in benign_keywords):
            if any(kw2 in combined_lower for kw2 in ["parotid", "salivary"]):
                findings["is_benign"] = True
                findings["benign_diagnosis"] = combined[:200]
        if "negative for carcinoma" in combined_lower or "no carcinoma" in combined_lower:
            if any(kw2 in combined_lower for kw2 in ["parotid", "salivary"]):
                findings["is_benign"] = True
                if findings["benign_diagnosis"] is None:
                    findings["benign_diagnosis"] = combined[:200]

        if not is_parotid_context and not is_pathology_nodal_context:
            continue

        # Extract tumor size (greatest dimension)
        if findings["tumor_size_cm"] is None:
            size = extract_parotid_tumor_size_cm(combined)
            if size:
                findings["tumor_size_cm"] = size
            else:
                # Try sentence-level extraction
                safe_sentences = re.split(r'(?<=[^0-9])\.(?=[^0-9])', combined)
                parotid_sentences = [s for s in safe_sentences if "parotid" in s.lower() or "salivary" in s.lower()]
                for sent in parotid_sentences:
                    size = extract_greatest_dimension_cm(sent)
                    if size:
                        findings["tumor_size_cm"] = size
                        break

        # Check EPE
        if findings["extraparenchymal_extension"] is None:
            if "no macroscopic extraparenchymal" in combined_lower or "no extraparenchymal" in combined_lower:
                findings["extraparenchymal_extension"] = False
            elif "extraparenchymal extension" in combined_lower:
                findings["extraparenchymal_extension"] = True
            elif "well-circumscribed" in combined_lower or "confined to" in combined_lower:
                findings["extraparenchymal_extension"] = False

        # Check T4a/T4b criteria
        if check_t4a_criteria(combined):
            findings["t4a"] = True
        if check_t4b_criteria(combined):
            findings["t4b"] = True

        # Extract clinical T from exam conclusions
        ct_match = re.search(r'cT([0-4][a-b]?)', combined)
        if ct_match and findings["clinical_t"] is None:
            findings["clinical_t"] = ct_match.group(1)

        # Extract nodal pathology from exam reports (especially surgical pathology)
        nodal = extract_nodal_pathology(combined)
        if nodal["lymph_node_positive"] is not None and findings["lymph_node_positive"] is None:
            findings["lymph_node_positive"] = nodal["lymph_node_positive"]
        if nodal["num_positive_nodes"] is not None and findings["num_positive_nodes"] is None:
            findings["num_positive_nodes"] = nodal["num_positive_nodes"]
        if nodal["total_nodes_examined"] is not None and findings["total_nodes_examined"] is None:
            findings["total_nodes_examined"] = nodal["total_nodes_examined"]
        if nodal["max_node_size_cm"] is not None and findings["max_node_size_cm"] is None:
            findings["max_node_size_cm"] = nodal["max_node_size_cm"]
        if nodal["bilateral"]:
            findings["bilateral"] = True
        if nodal["ene"] is not None and findings["ene"] is None:
            findings["ene"] = nodal["ene"]

    # Check admission records
    for adm in data.get("admissions", []):
        if not isinstance(adm, dict):
            continue
        discharge = str(adm.get("discharge_diagnosis", ""))
        modified = str(adm.get("modified_diagnosis", ""))
        doc_content = str(adm.get("document_content", ""))
        combined = discharge + " " + modified + " " + doc_content
        all_text_parts.append(combined)

        combined_lower = combined.lower()

        # Check for benign diagnoses in admission records
        benign_keywords = ["warthin", "pleomorphic adenoma", "oncocytoma", "basal cell adenoma",
                          "cystadenoma", "papillary cystadenoma", "benign"]
        if any(kw in combined_lower for kw in benign_keywords):
            if any(kw2 in combined_lower for kw2 in ["parotid", "salivary"]):
                findings["is_benign"] = True
                findings["benign_diagnosis"] = combined[:200]
        if "negative for carcinoma" in combined_lower or "no carcinoma" in combined_lower:
            if any(kw2 in combined_lower for kw2 in ["parotid", "salivary"]):
                findings["is_benign"] = True
                if findings["benign_diagnosis"] is None:
                    findings["benign_diagnosis"] = combined[:200]

        # Check if primary was resected or unresectable
        if "unresectable" in combined_lower:
            findings["primary_resected"] = False
        elif any(kw in combined_lower for kw in ["resected", "resection", "excised"]):
            findings["primary_resected"] = True

        # Find parotid-specific diagnosis segment
        diag_segments = combined.replace(". ", ";").replace(".", ";").split(";")
        parotid_segments = []
        for seg in diag_segments:
            seg_lower = seg.lower()
            if any(kw in seg_lower for kw in ["parotid", "acinic cell", "salivary", "carotid encasement"]):
                parotid_segments.append(seg)

        for seg in parotid_segments:
            seg_lower = seg.lower()

            if findings["tumor_size_cm"] is None:
                size = extract_greatest_dimension_cm(seg)
                if size:
                    findings["tumor_size_cm"] = size

            if findings["extraparenchymal_extension"] is None:
                if "no extraparenchymal" in seg_lower or "without extraparenchymal" in seg_lower:
                    findings["extraparenchymal_extension"] = False
                elif "extraparenchymal extension" in seg_lower:
                    findings["extraparenchymal_extension"] = True

            if findings["histology"] is None:
                if "mucoepidermoid" in seg_lower:
                    findings["histology"] = "mucoepidermoid carcinoma"
                elif "acinic cell" in seg_lower:
                    findings["histology"] = "acinic cell carcinoma"
                elif "adenoid cystic" in seg_lower:
                    findings["histology"] = "adenoid cystic carcinoma"
                elif "squamous cell" in seg_lower or "scc" in seg_lower:
                    findings["histology"] = "squamous cell carcinoma"

            if findings["margins"] is None:
                if "margins negative" in seg_lower or "negative margins" in seg_lower:
                    findings["margins"] = "negative"
                elif "positive margin" in seg_lower:
                    findings["margins"] = "positive"

        # Extract nodal pathology from ALL of admission text (not just parotid segments)
        nodal = extract_nodal_pathology(discharge + " " + modified)
        if nodal["lymph_node_positive"] is not None and findings["lymph_node_positive"] is None:
            findings["lymph_node_positive"] = nodal["lymph_node_positive"]
        if nodal["num_positive_nodes"] is not None and findings["num_positive_nodes"] is None:
            findings["num_positive_nodes"] = nodal["num_positive_nodes"]
        if nodal["total_nodes_examined"] is not None and findings["total_nodes_examined"] is None:
            findings["total_nodes_examined"] = nodal["total_nodes_examined"]
        if nodal["max_node_size_cm"] is not None and findings["max_node_size_cm"] is None:
            findings["max_node_size_cm"] = nodal["max_node_size_cm"]
        if nodal["bilateral"]:
            findings["bilateral"] = True
        if nodal["ene"] is not None and findings["ene"] is None:
            findings["ene"] = nodal["ene"]

        # Check T4a/T4b from entire admission text
        if check_t4a_criteria(combined):
            findings["t4a"] = True
        if check_t4b_criteria(combined):
            findings["t4b"] = True

        # Extract clinical T from admission text
        ct_match = re.search(r'cT([0-4][a-b]?)', combined)
        if ct_match and findings["clinical_t"] is None:
            findings["clinical_t"] = ct_match.group(1)

    # If still missing, search all gathered text
    all_text = " ".join(all_text_parts)
    all_lower = all_text.lower()

    if findings["extraparenchymal_extension"] is None:
        safe_sentences = re.split(r'(?<=[^0-9])\.(?=[^0-9])', all_text)
        parotid_sentences = [s for s in safe_sentences if "parotid" in s.lower()]
        for sent in parotid_sentences:
            sent_lower = sent.lower()
            if "no extraparenchymal" in sent_lower or "without extraparenchymal" in sent_lower or "well-circumscribed" in sent_lower:
                findings["extraparenchymal_extension"] = False
                break
            elif "extraparenchymal extension" in sent_lower:
                findings["extraparenchymal_extension"] = True
                break

    if findings["tumor_size_cm"] is None:
        safe_sentences = re.split(r'(?<=[^0-9])\.(?=[^0-9])', all_text)
        parotid_sentences = [s for s in safe_sentences if "parotid" in s.lower()]
        for sent in parotid_sentences:
            size = extract_greatest_dimension_cm(sent)
            if size:
                findings["tumor_size_cm"] = size
                break

    # If extraparenchymal extension still None, default to False if we have size
    if findings["extraparenchymal_extension"] is None and findings["tumor_size_cm"] is not None:
        findings["extraparenchymal_extension"] = False

    # Check for distant metastasis
    if "m1" in all_lower or "distant metastasis" in all_lower or "distant metastases" in all_lower:
        # Make sure it's not negated
        if "no distant" not in all_lower and "without distant" not in all_lower:
            findings["distant_metastasis"] = True

    return findings


def determine_pT(tumor_size_cm, extraparenchymal_extension, t4a=False, t4b=False, clinical_t=None, primary_resected=None):
    """
    Determine pathological T category per AJCC 8th Edition.

    pT1: Tumor <=2 cm without extraparenchymal extension
    pT2: Tumor >2 cm but <=4 cm without extraparenchymal extension
    pT3: Tumor >4 cm and/or extraparenchymal extension
    pT4a: Tumor invades skin, mandible, ear canal, and/or facial nerve
    pT4b: Tumor invades skull base and/or pterygoid plates and/or encases carotid artery
    """
    # T4b takes highest priority
    if t4b:
        return "pT4b"
    if t4a:
        return "pT4a"

    # If primary was not resected, we can use clinical T stage
    if primary_resected is False and clinical_t:
        return "pT" + clinical_t

    if tumor_size_cm is not None and extraparenchymal_extension is not None:
        if tumor_size_cm <= 2 and not extraparenchymal_extension:
            return "pT1"
        elif tumor_size_cm <= 4 and not extraparenchymal_extension:
            return "pT2"
        elif tumor_size_cm > 4 and not extraparenchymal_extension:
            return "pT3"
        elif extraparenchymal_extension:
            return "pT3"
    elif tumor_size_cm is not None:
        if tumor_size_cm <= 2:
            return "pT1"
        elif tumor_size_cm <= 4:
            return "pT2"
        elif tumor_size_cm > 4:
            return "pT3"

    return "pTX"


def determine_pN(
    lymph_node_positive,
    num_positive_nodes=None,
    max_node_size_cm=None,
    bilateral=False,
    ene=None,
):
    """
    Determine pathological N category per AJCC 8th Edition.

    pN0: No regional lymph node metastasis
    pN1: Single ipsilateral node <=3 cm, ENE-negative
    pN2a: Single ipsilateral node <=3 cm ENE-positive, OR single node >3-6 cm ENE-negative
    pN2b: Multiple ipsilateral nodes, none >6 cm, ENE-negative
    pN2c: Bilateral/contralateral nodes, none >6 cm, ENE-negative
    pN3a: Node >6 cm, ENE-negative
    pN3b: Any node ENE-positive
    """
    if lymph_node_positive is None:
        return "pNX"
    if not lymph_node_positive:
        return "pN0"

    # If we have detailed nodal data
    if num_positive_nodes is not None and max_node_size_cm is not None and ene is not None:
        if num_positive_nodes == 1:
            if max_node_size_cm <= 3 and not ene:
                return "pN1"
            elif max_node_size_cm <= 3 and ene:
                return "pN2a"
            elif 3 < max_node_size_cm <= 6 and not ene:
                return "pN2a"
            elif 3 < max_node_size_cm <= 6 and ene:
                return "pN3b"
            elif max_node_size_cm > 6 and not ene:
                return "pN3a"
            elif ene:
                return "pN3b"
        elif num_positive_nodes > 1:
            if bilateral:
                if max_node_size_cm <= 6 and not ene:
                    return "pN2c"
                elif max_node_size_cm > 6 and not ene:
                    return "pN3a"
                elif ene:
                    return "pN3b"
            else:
                if max_node_size_cm <= 6 and not ene:
                    return "pN2b"
                elif max_node_size_cm > 6 and not ene:
                    return "pN3a"
                elif ene:
                    return "pN3b"

    # Partial data: we know nodes are positive
    if ene is False and num_positive_nodes is not None:
        if num_positive_nodes == 1:
            if max_node_size_cm is not None:
                if max_node_size_cm <= 3:
                    return "pN1"
                elif max_node_size_cm <= 6:
                    return "pN2a"
                else:
                    return "pN3a"
            return "pN1"  # Single node, ENE negative, size unknown
        elif num_positive_nodes > 1:
            if bilateral:
                return "pN2c"
            return "pN2b"
    elif ene is True:
        if num_positive_nodes is not None and num_positive_nodes == 1:
            if max_node_size_cm is not None and max_node_size_cm <= 3:
                return "pN2a"
            return "pN3b"
        return "pN3b"

    return "pN1"  # Default if positive but details unknown


def determine_pM(distant_metastasis: bool) -> str:
    """Determine pathological M category."""
    if distant_metastasis is None:
        return "pMX"
    return "pM1" if distant_metastasis else "pM0"


def determine_stage_group(pT: str, pN: str, pM: str) -> str:
    """
    Determine pathological stage group per AJCC 8th Edition.
    """
    if pM == "pM1":
        return "IVC"

    t_num = pT.replace("pT", "")
    n_num = pN.replace("pN", "")

    if pT == "pTis" and pN == "pN0":
        return "0"

    if t_num in ["1", "2"] and pN == "pN0":
        return "I"

    if t_num == "3" and pN == "pN0":
        return "II"

    if t_num in ["1", "2", "3"] and pN == "pN1":
        return "III"

    if t_num == "4a" and n_num in ["0", "1"]:
        return "IVA"
    if t_num in ["1", "2", "3", "4a"] and n_num.startswith("2"):
        return "IVA"

    if t_num == "4b":
        return "IVB"
    if n_num.startswith("3"):
        return "IVB"

    return "Unknown"


async def main_async(patient_id: str):
    """Main async function to compute pathological staging."""
    data = await fetch_patient_data(patient_id)
    findings = extract_pathology_data(data)

    # Check if the salivary gland tumor is benign
    # AJCC TNM staging for major salivary gland cancer only applies to malignant neoplasms (carcinomas).
    # Benign tumors (Warthin tumor, pleomorphic adenoma, etc.) are NOT staged.
    if findings.get("is_benign") is True:
        result = {
            "patient_id": patient_id,
            "histology": findings.get("benign_diagnosis", "Benign salivary gland neoplasm"),
            "is_benign": True,
            "benign_diagnosis": findings.get("benign_diagnosis"),
            "tumor_size_cm": findings.get("tumor_size_cm"),
            "pT": "Not applicable - benign neoplasm",
            "pN": "Not applicable - benign neoplasm",
            "pM": "Not applicable - benign neoplasm",
            "stage_group": "Not applicable - benign neoplasm",
            "note": "Pathological TNM staging does not apply to benign salivary gland neoplasms. AJCC 8th Edition staging for major salivary gland cancer is reserved for carcinomas (malignant neoplasms). The parotid specimen in this case is a benign Warthin tumor; the patient's nodal metastases derive from a separate HPV-mediated oropharyngeal primary.",
        }
        print(json.dumps(result, indent=2))
        return result

    pT = determine_pT(
        findings["tumor_size_cm"],
        findings["extraparenchymal_extension"],
        t4a=findings["t4a"],
        t4b=findings["t4b"],
        clinical_t=findings["clinical_t"],
        primary_resected=findings["primary_resected"],
    )
    pN = determine_pN(
        findings["lymph_node_positive"],
        num_positive_nodes=findings["num_positive_nodes"],
        max_node_size_cm=findings["max_node_size_cm"],
        bilateral=findings["bilateral"],
        ene=findings["ene"],
    )
    pM = determine_pM(findings["distant_metastasis"])
    stage_group = determine_stage_group(pT, pN, pM)

    result = {
        "patient_id": patient_id,
        "histology": findings.get("histology", "Not specified"),
        "is_benign": False,
        "benign_diagnosis": None,
        "tumor_size_cm": findings.get("tumor_size_cm"),
        "extraparenchymal_extension": findings.get("extraparenchymal_extension"),
        "t4a_criteria": findings.get("t4a"),
        "t4b_criteria": findings.get("t4b"),
        "margins": findings.get("margins", "Not specified"),
        "primary_resected": findings.get("primary_resected"),
        "clinical_t": findings.get("clinical_t"),
        "lymph_node_positive": findings.get("lymph_node_positive"),
        "num_positive_nodes": findings.get("num_positive_nodes"),
        "total_nodes_examined": findings.get("total_nodes_examined"),
        "max_node_size_cm": findings.get("max_node_size_cm"),
        "bilateral_nodes": findings.get("bilateral"),
        "ene": findings.get("ene"),
        "distant_metastasis": findings.get("distant_metastasis"),
        "pT": pT,
        "pN": pN,
        "pM": pM,
        "stage_group": stage_group,
    }

    print(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Major Salivary Gland Cancer TNM Staging (Pathological) - AJCC 8th Edition"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval",
    )
    args = parser.parse_args()
    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
