#!/usr/bin/env python3
"""
Lip and Oral Cavity Cancer (Clinical) TNM Staging | AJCC 8th Edition (2017)

Calculates clinical T, N, and M categories for lip and oral cavity carcinoma
based on clinical examination, imaging, and endoscopic findings from the EHR.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for clinical data relevant to oral cavity cancer staging."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for clinical findings
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, chief_complaints, present_illness,
                   physical_examination, accessory_examination,
                   admission_diagnosis, discharge_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC LIMIT 5
            """
        }
    )

    # Query examination reports for imaging and endoscopy findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, exam_type, exam_item_name, exam_site,
                   exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC LIMIT 20
            """
        }
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_class_name,
                   main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC LIMIT 15
            """
        }
    )

    await manager.cleanup()

    def parse_mcp_result(raw):
        """Robustly parse MCP result data into a list of dicts."""
        if raw is None:
            return []
        # If it's a string, try to parse as JSON
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return []
        # If it's a list, check for sql_id/result wrapper
        if isinstance(raw, list):
            # Check if it's a wrapped structure like [{sql_id: 0, result: [...]}]
            if len(raw) > 0 and isinstance(raw[0], dict) and "result" in raw[0]:
                # Unwrap: combine all result arrays from all items
                all_rows = []
                for item in raw:
                    if isinstance(item, dict) and "result" in item:
                        inner = item["result"]
                        if isinstance(inner, list):
                            all_rows.extend(inner)
                        elif isinstance(inner, str):
                            try:
                                parsed = json.loads(inner)
                                if isinstance(parsed, list):
                                    all_rows.extend(parsed)
                            except (json.JSONDecodeError, TypeError):
                                pass
                return all_rows
            return raw
        # If it's a dict with result key
        if isinstance(raw, dict):
            if "result" in raw:
                inner = raw["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    try:
                        parsed = json.loads(inner)
                        if isinstance(parsed, list):
                            return parsed
                    except (json.JSONDecodeError, TypeError):
                        pass
            return [raw]
        return []

    data = {
        "admission": parse_mcp_result(admission_result),
        "exams": parse_mcp_result(exam_result),
        "diagnoses": parse_mcp_result(diag_result),
    }

    return data


def extract_clinical_parameters(data: dict) -> dict:
    """Extract staging-relevant clinical parameters from EHR data for oral cavity cancer."""

    params = {
        "tumor_size_cm": 0.0,
        "depth_of_invasion_mm": 0.0,
        "tumor_status": "no_evidence",
        "cortical_bone_invasion": False,
        "maxillary_sinvasion": False,
        "skin_of_face_invasion": False,
        "masticator_space_invasion": False,
        "pterygoid_plates_invasion": False,
        "skull_base_invasion": False,
        "ica_encasement": False,
        "node_laterality": "none",
        "number_of_positive_nodes": "none",
        "largest_node_cm": 0.0,
        "clinical_ene": False,
        "distant_metastasis": False,
        "clinical_notes": [],
    }

    # Combine all text for pattern matching
    all_text = ""

    # Process admission records
    for rec in data.get("admission", []):
        for field in ["chief_complaints", "present_illness", "physical_examination",
                      "accessory_examination", "admission_diagnosis", "discharge_diagnosis"]:
            val = rec.get(field, "") or ""
            all_text += val + " "

    # Process examination reports
    for rec in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion", "intact_exam_report", "medical_history",
                      "clinic_diag_name"]:
            val = rec.get(field, "") or ""
            all_text += val + " "

    # Process diagnoses
    for rec in data.get("diagnoses", []):
        val = rec.get("diagnosis_name", "") or ""
        all_text += val + " "

    all_text_lower = all_text.lower()

    # --- T Category Assessment for Oral Cavity ---
    # Check for visible oral cavity primary tumor
    oral_cavity_keywords = ["oral tongue", "floor of mouth", "buccal mucosa", "alveolar ridge",
                           "hard palate", "retromolar", "oral cavity", "lip", "gingiva",
                           "gingival", "mandibular alveolar", "maxillary alveolar"]

    has_oral_cavity_lesion = False
    for kw in oral_cavity_keywords:
        # Look for lesion/mass/tumor keywords near oral cavity site keywords
        pattern = rf"{kw}.*(lesion|mass|tumor|ulcer|nodule|carcinoma|malignancy)"
        if re.search(pattern, all_text_lower):
            has_oral_cavity_lesion = True
            break
        # Also check reverse order
        pattern_rev = rf"(lesion|mass|tumor|ulcer|nodule|carcinoma|malignancy).*{kw}"
        if re.search(pattern_rev, all_text_lower):
            has_oral_cavity_lesion = True
            break

    # Check explicit statements of no oral cavity lesion
    no_oral_lesion_patterns = [
        r"no oral ulceration",
        r"no.*oral.*(lesion|mass|tumor)",
        r"oral cavity.*(normal|unremarkable|clear)",
        r"base of tongue.*soft",
        r"no discrete.*oral",
        r"no obvious.*oral",
    ]

    explicitly_no_oral_lesion = False
    for pat in no_oral_lesion_patterns:
        if re.search(pat, all_text_lower):
            explicitly_no_oral_lesion = True
            break

    # Check for unknown primary / occult primary
    unknown_primary_patterns = [
        r"unknown primary",
        r"occult primary",
        r"no.*primary.*identified",
        r"no.*mucosal.*lesion",
        r"no.*primary.*found",
        r"cervical.*metastasis.*unknown",
        r"no.*discrete.*mucosal",
    ]

    is_unknown_primary = False
    for pat in unknown_primary_patterns:
        if re.search(pat, all_text_lower):
            is_unknown_primary = True
            break

    # Determine tumor status
    if explicitly_no_oral_lesion or is_unknown_primary:
        params["tumor_status"] = "no_evidence"
        params["tumor_size_cm"] = 0.0
        params["depth_of_invasion_mm"] = 0.0
        params["clinical_notes"].append("No visible oral cavity primary tumor identified on clinical exam or imaging")
    elif has_oral_cavity_lesion:
        params["tumor_status"] = "invasive"
        # Try to extract tumor size
        size_patterns = [
            rf"tumor.*?(\d+\.?\d*)\s*cm",
            rf"(\d+\.?\d*)\s*cm.*?tumor",
            rf"lesion.*?(\d+\.?\d*)\s*cm",
            rf"(\d+\.?\d*)\s*cm.*?lesion",
            rf"measuring\s*(\d+\.?\d*)\s*cm",
        ]
        for pat in size_patterns:
            match = re.search(pat, all_text_lower)
            if match:
                params["tumor_size_cm"] = float(match.group(1))
                break

        # Try to extract depth of invasion
        doi_patterns = [
            rf"depth.*?invasion.*?(\d+\.?\d*)\s*mm",
            rf"doi.*?(\d+\.?\d*)\s*mm",
            rf"(\d+\.?\d*)\s*mm.*?depth.*?invasion",
        ]
        for pat in doi_patterns:
            match = re.search(pat, all_text_lower)
            if match:
                params["depth_of_invasion_mm"] = float(match.group(1))
                break
    else:
        # No specific mention of oral cavity lesion
        params["tumor_status"] = "no_evidence"
        params["clinical_notes"].append("No oral cavity primary tumor described in clinical records")

    # Check for T4 features
    t4b_patterns = [
        (r"masticator space.*invasion|invades?\s+masticator", "masticator_space_invasion"),
        (r"pterygoid plate.*invasion|invades?\s+pterygoid", "pterygoid_plates_invasion"),
        (r"skull base.*invasion|invades?\s+skull base", "skull_base_invasion"),
        (r"internal carotid.*encase|encases?\s+internal carotid|ica.*encase", "ica_encasement"),
    ]

    t4a_patterns = [
        (r"cortical bone.*invasion|invades?\s+(cortical bone|cortex of mandible|cortex of maxilla)", "cortical_bone_invasion"),
        (r"maxillary sinus.*invasion|invades?\s+maxillary sinus", "maxillary_sinvasion"),
        (r"skin of face.*invasion|invades?\s+skin", "skin_of_face_invasion"),
    ]

    for pat, key in t4b_patterns:
        if re.search(pat, all_text_lower):
            params[key] = True

    for pat, key in t4a_patterns:
        if re.search(pat, all_text_lower):
            params[key] = True

    # --- N Category Assessment ---
    # Check for nodal disease
    node_size_patterns = [
        rf"largest\s+(\d+\.?\d*)\s*cm",
        rf"largest.*?(\d+\.?\d*)\s*cm",
        rf"(\d+\.?\d*)\s*cm\s*(short axis|long axis)",
        rf"short axis.*?(\d+\.?\d*)\s*cm",
        rf"node.*?(\d+\.?\d*)\s*cm",
        rf"lymph.*?\(?(\d+\.?\d*)\s*cm\)?",
        rf"lymphadenopathy.*?\(?(\d+\.?\d*)\s*cm\)?",
        rf"\(?(\d+\.?\d*)\s*cm[,\s]+(\d+\.?\d*)\s*cm\)?",
        rf"(\d+\.?\d*)\s*cm.*?(node|lymph)",
    ]

    found_node_size = False
    max_node_size = 0.0
    for pat in node_size_patterns:
        for match in re.finditer(pat, all_text_lower):
            try:
                size_val = float(match.group(1))
                if size_val > max_node_size:
                    max_node_size = size_val
                    found_node_size = True
            except (ValueError, IndexError):
                pass

    if found_node_size and max_node_size > 0:
        params["largest_node_cm"] = max_node_size

    # Check for nodal laterality
    if re.search(r"bilateral.*(node|lymph|level)", all_text_lower):
        params["node_laterality"] = "bilateral"
    elif re.search(r"contralateral.*(node|lymph|level)", all_text_lower):
        params["node_laterality"] = "contralateral"
    elif re.search(r"ipsilateral.*(node|lymph|level)|left.*(level|node|lymph)|right.*(level|node|lymph)", all_text_lower):
        params["node_laterality"] = "ipsilateral"

    # Check for number of nodes - more comprehensive patterns
    if re.search(r"multiple.*(node|lymph|level)|nodes.*enlarged|lymphadenopathy|level[s]?\s+(ii|iii|iv|v|i)|\d+\.?\d*\s*cm.*\d+\.?\d*\s*cm", all_text_lower):
        params["number_of_positive_nodes"] = "multiple"
    elif re.search(r"single.*(node|lymph)|solitary.*(node|lymph)|one.*(node|lymph)", all_text_lower):
        params["number_of_positive_nodes"] = "single"
    # If we found multiple node sizes in parentheses like (2.8 cm, 2.2 cm), it's multiple
    if re.search(r"\(\d+\.?\d*\s*cm[,\s]+\d+\.?\d*\s*cm\)", all_text_lower):
        params["number_of_positive_nodes"] = "multiple"

    # Check for ENE - only set True for clinically overt ENE
    if re.search(r"extranodal extension|extracapsular extension|ene\\b|overt.*extranodal|matted.*node|skin involvement.*node", all_text_lower):
        # For clinical staging, only clinically overt ENE counts
        if not re.search(r"no.*(extranodal|extracapsular|ene)", all_text_lower):
            params["clinical_ene"] = True

    # --- M Category Assessment ---
    if re.search(r"distant metastas|pulmonary metastas|liver metastas|bone metastas|m1", all_text_lower):
        # Exclude negative statements
        if not re.search(r"no.*distant|no.*metastas|no evidence.*metastas|without.*metastas", all_text_lower):
            params["distant_metastasis"] = True

    # Explicitly check for M0
    if re.search(r"no distant|no evidence.*distant|no.*metastas|m0", all_text_lower):
        params["distant_metastasis"] = False

    return params


def calculate_clinical_t(params: dict) -> tuple:
    """Calculate clinical T category per AJCC 8th edition for lip and oral cavity."""

    notes = []

    if params["tumor_status"] == "cannot_assess":
        return "TX", ["Primary tumor cannot be assessed"]
    if params["tumor_status"] == "in_situ":
        return "Tis", ["Carcinoma in situ"]
    if params["tumor_status"] == "no_evidence":
        return "T0", ["No evidence of primary tumor in oral cavity"]

    # T4b check (highest priority for invasive tumors)
    if params["ica_encasement"]:
        return "T4b", ["Tumor encases internal carotid artery"]
    if params["skull_base_invasion"]:
        return "T4b", ["Tumor invades skull base"]
    if params["masticator_space_invasion"] and params["pterygoid_plates_invasion"]:
        return "T4b", ["Tumor invades masticator space and pterygoid plates"]

    # T4a check
    if params["cortical_bone_invasion"] or params["maxillary_sinvasion"] or params["skin_of_face_invasion"]:
        reasons = []
        if params["cortical_bone_invasion"]:
            reasons.append("Tumor invades cortical bone")
        if params["maxillary_sinvasion"]:
            reasons.append("Tumor invades maxillary sinus")
        if params["skin_of_face_invasion"]:
            reasons.append("Tumor invades skin of face/deep structures")
        return "T4a", reasons

    # T1-T3 based on size and DOI
    size = params["tumor_size_cm"]
    doi = params["depth_of_invasion_mm"]

    if size <= 2 and doi <= 5:
        return "T1", [f"Tumor ≤2 cm ({size} cm) and DOI ≤5 mm ({doi} mm)"]
    elif size <= 2 and doi > 5 and doi <= 10:
        return "T2", [f"Tumor ≤2 cm ({size} cm) and DOI >5-10 mm ({doi} mm)"]
    elif size > 2 and size <= 4 and doi <= 10:
        return "T2", [f"Tumor >2-4 cm ({size} cm) and DOI ≤10 mm ({doi} mm)"]
    elif size > 2 and size <= 4 and doi > 10:
        return "T3", [f"Tumor >2-4 cm ({size} cm) and DOI >10 mm ({doi} mm)"]
    elif size > 4 and doi <= 10:
        return "T3", [f"Tumor >4 cm ({size} cm) and DOI ≤10 mm ({doi} mm)"]
    elif size > 4 and doi > 10:
        # Per AJCC 8th, tumor >4 cm with DOI >10 mm is T4a for oral cavity
        return "T4a", [f"Tumor >4 cm ({size} cm) with DOI >10 mm ({doi} mm)"]
    else:
        # Default based on available info
        if size > 0:
            if size <= 2:
                return "T1", [f"Tumor ≤2 cm ({size} cm), DOI not specified"]
            elif size <= 4:
                return "T2", [f"Tumor >2-4 cm ({size} cm), DOI not specified"]
            else:
                return "T3", [f"Tumor >4 cm ({size} cm), DOI not specified"]
        return "T0", ["Insufficient data to assign T category; defaulting to T0"]


def calculate_clinical_n(params: dict) -> tuple:
    """Calculate clinical N category per AJCC 8th edition for lip and oral cavity."""

    notes = []

    if params["largest_node_cm"] == 0 and params["number_of_positive_nodes"] == "none":
        return "N0", ["No regional lymph node metastasis identified"]

    # N3b: ENE positive
    if params["clinical_ene"]:
        return "N3b", [f"Clinically overt extranodal extension present"]

    # N3a: Any node >6 cm without ENE
    if params["largest_node_cm"] > 6:
        return "N3a", [f"Single node >6 cm ({params['largest_node_cm']} cm) without ENE"]

    # N2c: Bilateral or contralateral nodes ≤6 cm without ENE
    if params["node_laterality"] == "bilateral":
        return "N2c", [f"Bilateral lymph nodes ≤6 cm without ENE"]
    if params["node_laterality"] == "contralateral":
        return "N2c", [f"Contralateral lymph nodes ≤6 cm without ENE"]

    # N2b: Multiple ipsilateral nodes ≤6 cm without ENE
    if params["number_of_positive_nodes"] == "multiple" and params["node_laterality"] == "ipsilateral":
        return "N2b", [f"Multiple ipsilateral lymph nodes ≤6 cm ({params['largest_node_cm']} cm) without ENE"]

    # N2a: Single ipsilateral node >3-6 cm without ENE
    if params["number_of_positive_nodes"] == "single" and params["node_laterality"] == "ipsilateral" and params["largest_node_cm"] > 3:
        return "N2a", [f"Single ipsilateral node >3-6 cm ({params['largest_node_cm']} cm) without ENE"]

    # N1: Single ipsilateral node ≤3 cm without ENE
    if params["number_of_positive_nodes"] == "single" and params["node_laterality"] == "ipsilateral" and params["largest_node_cm"] <= 3:
        return "N1", [f"Single ipsilateral node ≤3 cm ({params['largest_node_cm']} cm) without ENE"]

    # If multiple nodes detected but laterality unclear, default to N2b
    if params["number_of_positive_nodes"] == "multiple" and params["largest_node_cm"] <= 6:
        return "N2b", [f"Multiple lymph nodes ≤6 cm ({params['largest_node_cm']} cm) without ENE (laterality assumed ipsilateral)"]

    # If single node detected but laterality unclear
    if params["number_of_positive_nodes"] == "single":
        if params["largest_node_cm"] > 3 and params["largest_node_cm"] <= 6:
            return "N2a", [f"Single node >3-6 cm ({params['largest_node_cm']} cm) without ENE (laterality assumed ipsilateral)"]
        elif params["largest_node_cm"] <= 3:
            return "N1", [f"Single node ≤3 cm ({params['largest_node_cm']} cm) without ENE (laterality assumed ipsilateral)"]

    # Fallback based on node size
    if params["largest_node_cm"] > 0:
        if params["largest_node_cm"] <= 3:
            return "N1", [f"Lymph node metastasis present, largest {params['largest_node_cm']} cm"]
        elif params["largest_node_cm"] <= 6:
            return "N2b", [f"Lymph node metastasis present, largest {params['largest_node_cm']} cm, assumed multiple ipsilateral"]
        else:
            return "N3a", [f"Lymph node >6 cm ({params['largest_node_cm']} cm)"]

    return "NX", ["Regional lymph nodes cannot be assessed"]


def calculate_clinical_m(params: dict) -> tuple:
    """Calculate clinical M category."""
    if params["distant_metastasis"]:
        return "M1", ["Distant metastasis present"]
    return "M0", ["No distant metastasis"]


def determine_stage_group(t: str, n: str, m: str) -> str:
    """Determine overall clinical stage group per AJCC 8th edition."""

    if m == "M1":
        return "Stage IVC"

    if t.startswith("T4b"):
        return "Stage IVB"

    if n.startswith("N3"):
        return "Stage IVB"

    if t.startswith("Tis") and n == "N0" and m == "M0":
        return "Stage 0"

    if t == "T1" and n == "N0" and m == "M0":
        return "Stage I"

    if t == "T2" and n == "N0" and m == "M0":
        return "Stage II"

    if t == "T3" and n == "N0" and m == "M0":
        return "Stage III"

    if t in ["T1", "T2", "T3"] and n == "N1" and m == "M0":
        return "Stage III"

    # Stage IVA
    if t == "T4a" and n in ["N0", "N1"] and m == "M0":
        return "Stage IVA"
    if t in ["T1", "T2", "T3", "T4a"] and n in ["N2a", "N2b", "N2c"] and m == "M0":
        return "Stage IVA"

    # T0 with nodal disease - unknown primary with nodal metastasis
    # Staged based on N category alone
    if t == "T0" and n == "N1" and m == "M0":
        return "Stage III"
    if t == "T0" and n in ["N2a", "N2b", "N2c"] and m == "M0":
        return "Stage IVA"
    if t == "T0" and n.startswith("N3") and m == "M0":
        return "Stage IVB"
    if t == "T0" and n == "N0" and m == "M0":
        return "No evidence of malignancy (T0 N0 M0)"

    return "Stage IV (unspecified)"


async def main(patient_id: str):
    """Main function to calculate clinical TNM staging for oral cavity cancer."""

    print(f"=" * 70)
    print(f"Lip and Oral Cavity Cancer (Clinical) TNM Staging | AJCC 8th Ed.")
    print(f"=" * 70)
    print(f"Patient ID: {patient_id}")
    print()

    # Query patient data from EHR
    data = await query_patient_data(patient_id)

    # Extract clinical parameters
    params = extract_clinical_parameters(data)

    print("--- Extracted Clinical Parameters ---")
    for key, value in params.items():
        if key != "clinical_notes" and value not in [False, 0, 0.0, "none", "no_evidence"]:
            print(f"  {key}: {value}")
    if params["clinical_notes"]:
        print("  Clinical Notes:")
        for note in params["clinical_notes"]:
            print(f"    - {note}")
    print()

    # Calculate T category
    cT, t_reasons = calculate_clinical_t(params)
    print(f"Clinical T Category: {cT}")
    for r in t_reasons:
        print(f"  Reason: {r}")

    # Calculate N category
    cN, n_reasons = calculate_clinical_n(params)
    print(f"Clinical N Category: {cN}")
    for r in n_reasons:
        print(f"  Reason: {r}")

    # Calculate M category
    cM, m_reasons = calculate_clinical_m(params)
    print(f"Clinical M Category: {cM}")
    for r in m_reasons:
        print(f"  Reason: {r}")

    # Determine stage group
    stage = determine_stage_group(cT, cN, cM)
    print()
    print(f"=" * 70)
    print(f"FINAL CLINICAL STAGE: {cT} {cN} {cM} ({stage})")
    print(f"=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Lip and Oral Cavity Cancer (Clinical) TNM Staging | AJCC 2017"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR lookup"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
