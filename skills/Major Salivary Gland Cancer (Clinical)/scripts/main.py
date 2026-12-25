#!/usr/bin/env python3
"""
Major Salivary Gland Cancer (Clinical): cTNM Staging | AJCC 2017

Clinical TNM staging for major salivary gland cancers (parotid, submandibular,
sublingual) based on AJCC 8th edition (2017).
Determines cT, cN, cM categories and overall clinical stage group.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def unwrap_sql_result(raw_result) -> list:
    """Unwrap MCP SQL executor result into a flat list of row dicts."""
    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw_result

    if isinstance(parsed, list):
        if len(parsed) == 0:
            return []
        first = parsed[0]
        if isinstance(first, dict) and "sql_id" in first and "result" in first:
            rows = []
            for entry in parsed:
                result_data = entry.get("result", [])
                if isinstance(result_data, list):
                    rows.extend(result_data)
                elif isinstance(result_data, dict):
                    rows.append(result_data)
            return rows
        else:
            return [r for r in parsed if isinstance(r, dict)]

    if isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, dict):
                return [inner]
        return [parsed]

    return []


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for clinical staging data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    exam_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT report_id, exam_type, exam_item_name, exam_site,
                   exam_findings, exam_conclusion, summary_note,
                   intact_exam_report, clinic_diag_name, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            ORDER BY report_time DESC
            """
        },
    )

    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name,
                   diagnosis_source, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            ORDER BY diagnosis_time DESC
            """
        },
    )

    adm_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, accessory_examination, initial_diagnosis,
                   modified_diagnosis, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            ORDER BY record_time DESC
            """
        },
    )

    await manager.cleanup()

    exam_rows = unwrap_sql_result(exam_raw)
    diag_rows = unwrap_sql_result(diag_raw)
    adm_rows = unwrap_sql_result(adm_raw)

    return {
        "examination_reports": exam_rows,
        "diagnostic_records": diag_rows,
        "admission_records": adm_rows,
    }


def collect_all_text(data: dict) -> str:
    """Collect all relevant clinical text from the patient data."""
    all_text_parts = []

    for report in data.get("examination_reports", []):
        if isinstance(report, dict):
            for field in ["exam_findings", "exam_conclusion", "summary_note",
                          "intact_exam_report", "clinic_diag_name", "medical_history",
                          "exam_item_name", "exam_site"]:
                val = report.get(field, "") or ""
                all_text_parts.append(str(val))

    for diag in data.get("diagnostic_records", []):
        if isinstance(diag, dict):
            for field in ["diagnosis_name", "diagnosis_source"]:
                val = diag.get(field, "") or ""
                all_text_parts.append(str(val))

    for adm in data.get("admission_records", []):
        if isinstance(adm, dict):
            for field in ["document_content", "accessory_examination",
                          "initial_diagnosis", "modified_diagnosis",
                          "admission_diagnosis"]:
                val = adm.get(field, "") or ""
                all_text_parts.append(str(val))

    return " ".join(all_text_parts)


def determine_ct(all_text: str) -> tuple:
    """
    Determine clinical T category for major salivary gland cancer (AJCC 8th Ed).

    cT1: Tumor <=2 cm without extraparenchymal extension
    cT2: Tumor >2 cm but <=4 cm without extraparenchymal extension
    cT3: Tumor >4 cm and/or extraparenchymal extension
    cT4a: Tumor invades skin, mandible, ear canal, and/or facial nerve
    cT4b: Tumor invades skull base and/or pterygoid plates and/or encases carotid artery
    cTX: Primary tumor cannot be assessed / no primary identified
    """
    text = all_text.lower()
    reasons = []

    # First check: if no primary salivary gland tumor is identified on imaging,
    # T category must be cTX regardless of any size measurements
    # (size measurements would be nodal, not primary tumor)
    no_primary_keywords = [
        "no parotid mass", "no parotid lesion", "no salivary gland mass",
        "no salivary gland lesion", "no glandular mass", "no primary identified",
        "no definite primary", "no obvious primary", "no apparent primary",
        "occult primary", "primary unknown", "unknown primary",
        "no parotid abnormality", "no submandibular mass",
    ]
    has_primary_keywords = [
        "parotid mass", "parotid lesion", "parotid tumor", "parotid malignancy",
        "submandibular mass", "submandibular lesion", "submandibular tumor",
        "sublingual mass", "sublingual lesion", "sublingual tumor",
        "salivary gland mass", "salivary gland tumor", "salivary gland malignancy",
    ]
    no_primary = any(kw in text for kw in no_primary_keywords)
    # Check has_primary only if the keyword is NOT negated
    has_primary = False
    for kw in has_primary_keywords:
        idx = text.find(kw)
        while idx != -1:
            # Check if preceded by negation within 10 chars
            preceding = text[max(0, idx - 10):idx]
            if not any(neg in preceding for neg in ["no ", "no ", "without ", "negative ", "absent "]):
                has_primary = True
                break
            idx = text.find(kw, idx + 1)

    if no_primary and not has_primary:
        reasons.append("No primary salivary gland tumor identified on clinical/imaging evaluation; primary site unknown")
        return "cTX", reasons

    # Check T4b criteria first (highest priority)
    t4b_keywords = [
        "encases carotid", "encasing carotid", "encasement of carotid",
        "encasement of the carotid", "encases the carotid",
        "carotid encasement", "encases ica", "encasement of ica",
        "skull base invasion", "invades skull base", "skull base involvement",
        "pterygoid plate", "pterygoid invasion",
        ">270-degree", ">270 degree", "greater than 270",
    ]
    for kw in t4b_keywords:
        if kw in text:
            reasons.append(f"T4b criterion present: {kw}")
            return "cT4b", reasons

    # Check T4a criteria
    t4a_keywords = [
        "invades skin", "skin invasion", "involves skin",
        "mandible invasion", "invades mandible", "mandibular invasion",
        "ear canal invasion", "invades ear canal", "external auditory canal invasion",
        "facial nerve invasion", "invades facial nerve", "facial nerve involvement",
    ]
    for kw in t4a_keywords:
        if kw in text:
            reasons.append(f"T4a criterion present: {kw}")
            return "cT4a", reasons

    # Check for extraparenchymal extension (with negation handling)
    extraparenchymal_keywords = [
        "extraparenchymal extension", "extraparenchymal spread",
        "extends beyond the gland", "extracapsular extension of the gland",
    ]
    # Negation patterns that indicate NO extraparenchymal extension
    extraparenchymal_negation_keywords = [
        "no extraparenchymal extension", "no macroscopic extraparenchymal",
        "no extraparenchymal spread", "without extraparenchymal extension",
        "without extraparenchymal spread", "no extracapsular extension of the gland",
        "negative for extraparenchymal", "absent extraparenchymal",
    ]
    has_extraparenchymal_negation = any(kw in text for kw in extraparenchymal_negation_keywords)
    has_extraparenchymal = any(kw in text for kw in extraparenchymal_keywords) and not has_extraparenchymal_negation

    # Extract tumor size - prioritize sizes directly associated with salivary gland
    # Avoid picking up sizes from other synchronous primaries
    salivary_keywords = ["parotid", "submandibular", "sublingual", "salivary"]
    other_organ_keywords = ["tonsil", "thyroid", "laryn", "supraglottic", "glottic",
                           "pharyn", "esophag", "nasal", "nasopharyn", "tongue",
                           "oropharyn", "hypopharyn"]
    max_size = None

    # Strategy 1: Find sizes in the same noun phrase as a salivary gland keyword
    # Look for patterns: "X.X cm ... gland_keyword" or "gland_keyword ... X.X cm"
    # with no other organ keyword between them (within ~60 char window)
    for gland_kw in salivary_keywords:
        for match in re.finditer(gland_kw, text):
            pos = match.start()
            # Check preceding window for size
            pre_start = max(0, pos - 60)
            pre_window = text[pre_start:pos]
            if not any(okw in pre_window for okw in other_organ_keywords):
                size_matches = re.findall(r'(\d+\.?\d*)\s*cm', pre_window)
                for s in size_matches:
                    try:
                        val = float(s)
                        if val >= 0.5 and (max_size is None or val > max_size):
                            max_size = val
                    except ValueError:
                        continue
            # Check following window for size
            post_end = min(len(text), pos + len(gland_kw) + 60)
            post_window = text[pos + len(gland_kw):post_end]
            if not any(okw in post_window for okw in other_organ_keywords):
                size_matches = re.findall(r'(\d+\.?\d*)\s*cm', post_window)
                for s in size_matches:
                    try:
                        val = float(s)
                        if val >= 0.5 and (max_size is None or val > max_size):
                            max_size = val
                    except ValueError:
                        continue

    # Strategy 2: Look for specific patterns typical of salivary gland descriptions
    if max_size is None:
        salivary_context_patterns = [
            r'(\d+\.?\d*)\s*cm\s*,?\s*(?:well-circumscribed|superficial|deep|lobe)',
            r'(\d+\.?\d*)\s*cm\s+(?:well-circumscribed|superficial|deep|lobe)',
        ]
        for pattern in salivary_context_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for s in matches:
                try:
                    val = float(s)
                    if val >= 0.5 and (max_size is None or val > max_size):
                        max_size = val
                except ValueError:
                    continue

    # Strategy 3: Last resort - general size extraction
    if max_size is None:
        size_pattern = r'(\d+\.?\d*)\s*x\s*(\d+\.?\d*)\s*cm'
        size_matches = re.findall(size_pattern, text)
        if size_matches:
            sizes = [max(float(m[0]), float(m[1])) for m in size_matches]
            tumor_sizes = [s for s in sizes if s >= 1.0]
            if tumor_sizes:
                max_size = max(tumor_sizes)

    if max_size is None:
        simple_size = re.findall(r'(\d+\.?\d*)\s*cm', text)
        if simple_size:
            vals = [float(s) for s in simple_size]
            tumor_sizes = [v for v in vals if v >= 1.0]
            if tumor_sizes:
                max_size = max(tumor_sizes)

    # Determine T category based on size and extension
    if max_size is not None:
        if max_size <= 2.0 and not has_extraparenchymal:
            reasons.append(f"Tumor ≤2 cm ({max_size} cm) without extraparenchymal extension")
            return "cT1", reasons
        elif max_size <= 4.0 and not has_extraparenchymal:
            reasons.append(f"Tumor >2 cm but ≤4 cm ({max_size} cm) without extraparenchymal extension")
            return "cT2", reasons
        elif max_size > 4.0 or has_extraparenchymal:
            t3_reasons = []
            if max_size > 4.0:
                t3_reasons.append(f"Tumor >4 cm ({max_size} cm)")
            if has_extraparenchymal:
                t3_reasons.append("Extraparenchymal extension")
            reasons.extend(t3_reasons)
            return "cT3", reasons
    elif has_extraparenchymal:
        reasons.append("Extraparenchymal extension")
        return "cT3", reasons

    reasons.append("Insufficient data to determine T category")
    return "cTX", reasons


def determine_cn(all_text: str) -> tuple:
    """
    Determine clinical N category for major salivary gland cancer (AJCC 8th Ed).
    Uses ENE (extranodal extension) for classification per AJCC 8th edition.

    cN0: No regional lymph node metastasis
    cN1: Single ipsilateral node ≤3 cm, ENE(−)
    cN2a: Single ipsilateral node >3 cm but ≤6 cm, ENE(−); OR single node ≤3 cm with clinically overt ENE(+)
    cN2b: Multiple ipsilateral nodes, none >6 cm, ENE(−)
    cN2c: Bilateral or contralateral nodes, none >6 cm, ENE(−)
    cN3a: Any node >6 cm, ENE(−)
    cN3b: Any node with clinically overt ENE(+)
    """
    text = all_text.lower()
    reasons = []

    # Early check: explicit negation of adenopathy for this primary
    # These phrases indicate NO nodal disease attributable to the salivary gland primary
    # This is especially important in multi-primary scenarios where nodal findings
    # may be related to other primaries (e.g., tonsillar carcinoma)
    no_adenopathy_keywords = [
        "no additional pathologic adenopathy", "no further adenopathy",
        "no other adenopathy", "no other pathologic adenopathy",
        "no additional pathologic lymph", "no further pathologic lymph",
        "no suspicious cervical lymph nodes",
        "no clinically or radiographic evidence of cervical lymphadenopathy",
        "no clinical or radiographic evidence of cervical lymphadenopathy",
        "no lymphadenopathy on that side",
        "no lymphadenopathy associated with parotid",
        "no lymphadenopathy associated with salivary",
        "no regional nodal metastasis for salivary",
    ]
    for kw in no_adenopathy_keywords:
        if kw in text:
            reasons.append(f"No salivary-gland-attributable adenopathy identified ('{kw}' found)")
            return "cN0", reasons

    # Check for clinically overt ENE
    ene_negative_keywords = [
        "no extranodal", "no extracapsular", "no ene", "ene negative",
        "without extranodal", "without extracapsular",
        "without gross extranodal", "without gross extracapsular",
        "no gross extranodal", "no gross extracapsular",
        "no clinical extranodal", "no clinical extracapsular",
        "no clinically overt ene", "no radiographic extranodal",
    ]
    ene_positive_keywords = [
        "extranodal extension", "extracapsular extension", "ene positive",
        "clinically overt ene", "ene present",
    ]
    has_ene_negative = any(kw in text for kw in ene_negative_keywords)
    has_ene_positive = any(kw in text for kw in ene_positive_keywords)
    clinical_ene = has_ene_positive and not has_ene_negative

    # Check for bilateral/contralateral nodes
    has_bilateral = any(kw in text for kw in ["bilateral node", "bilateral lymph",
                                                "bilateral cervical", "contralateral node",
                                                "contralateral lymph"])

    # Check for multiple ipsilateral nodes
    has_multiple_ipsilateral = any(kw in text for kw in [
        "multiple ipsilateral", "multiple level ii", "multiple level iii",
        "multiple enlarged", "multiple right level", "multiple left level",
        "nodal grouping", "nodes up to", "level ii nodes",
        "cn2b",
    ])

    # Also detect multiple ipsilateral nodes by counting level references on same side
    left_level_matches = re.findall(r'left level\s+[iv]+[ab]?', text)
    right_level_matches = re.findall(r'right level\s+[iv]+[ab]?', text)
    total_ipsi_refs = len(left_level_matches) + len(right_level_matches)
    if total_ipsi_refs >= 2:
        has_multiple_ipsilateral = True

    # Check for any nodal metastasis
    has_nodal_mets = any(kw in text for kw in [
        "metastatic", "metastasis", "malignant node", "adenopathy",
        "lymphadenopathy", "node positive", "nodal disease",
        "nodal metastasis", "nodal involvement", "nodal conglomerate",
    ])

    # Extract node sizes
    node_sizes = []
    node_size_patterns = [
        r'(?:nodes?|lymph\s+nodes?)\s+(?:up\s+to|measuring|largest|of)\s+(\d+\.?\d*)\s*cm',
        r'(?:up\s+to|largest|maximum)\s+(\d+\.?\d*)\s*cm',
        r'(\d+\.?\d*)\s*cm\s+(?:necrotic\s+)?(?:right|left)\s+level',
        r'level\s+[iv]+[ab]?\s+(?:node|lymph).*?(\d+\.?\d*)\s*cm',
    ]
    for pattern in node_size_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for m in matches:
            try:
                val = float(m)
                if val not in node_sizes and 0.5 <= val <= 10.0:
                    node_sizes.append(val)
            except ValueError:
                continue

    # Also extract all size mentions from node descriptions
    all_cm_sizes = re.findall(r'(\d+\.\d+)\s*cm', text)
    for s in all_cm_sizes:
        try:
            val = float(s)
            if val not in node_sizes and 0.5 <= val <= 10.0:
                node_sizes.append(val)
        except ValueError:
            continue

    max_node_size = max(node_sizes) if node_sizes else None

    # No nodal disease detected
    if not has_nodal_mets and not node_sizes and not has_multiple_ipsilateral:
        reasons.append("No regional lymph node metastasis identified")
        return "cN0", reasons

    # N3b: clinically overt ENE(+)
    if clinical_ene:
        reasons.append("Clinically overt extranodal extension (ENE+)")
        return "cN3b", reasons

    # N3a: node >6 cm without ENE
    if max_node_size and max_node_size > 6.0:
        reasons.append(f"Lymph node >6 cm ({max_node_size} cm) without ENE")
        return "cN3a", reasons

    # Bilateral/contralateral nodes -> cN2c
    if has_bilateral:
        reasons.append("Bilateral or contralateral lymph nodes, none >6 cm, ENE(−)")
        return "cN2c", reasons

    # Multiple ipsilateral nodes -> cN2b
    if has_multiple_ipsilateral:
        size_str = f", largest {max_node_size} cm" if max_node_size else ""
        reasons.append(f"Multiple ipsilateral lymph nodes{size_str}, ENE(−)")
        return "cN2b", reasons

    # Single node - determine by size
    if max_node_size:
        if max_node_size <= 3.0:
            reasons.append(f"Single ipsilateral lymph node ≤3 cm ({max_node_size} cm), ENE(−)")
            return "cN1", reasons
        elif max_node_size <= 6.0:
            reasons.append(f"Single ipsilateral lymph node >3 cm but ≤6 cm ({max_node_size} cm), ENE(−)")
            return "cN2a", reasons
        else:
            reasons.append(f"Lymph node >6 cm ({max_node_size} cm), ENE(−)")
            return "cN3a", reasons

    # Nodal metastasis present but can't determine specifics
    if has_nodal_mets:
        reasons.append("Nodal metastasis present, defaulting to least advanced known category")
        return "cN1", reasons

    reasons.append("No regional lymph node metastasis identified")
    return "cN0", reasons


def determine_cm(all_text: str) -> tuple:
    """
    Determine clinical M category.

    cM0: No distant metastasis
    cM1: Distant metastasis present
    """
    text = all_text.lower()
    reasons = []

    m0_keywords = [
        "no distant metastasis", "no distant disease", "no distant hypermetabolic",
        "no evidence of distant", "without distant metastasis",
        "no distant metastatic", "cm0", "no thoracic metastatic",
        "no pulmonary nodules", "negative for metastasis",
        "no intrathoracic metastasis",
    ]

    m1_keywords = [
        "distant metastasis", "metastatic disease to", "pulmonary metastasis",
        "liver metastasis", "bone metastasis", "brain metastasis",
        "cm1", "hematogenous spread", " distant mets",
    ]

    for kw in m0_keywords:
        if kw in text:
            reasons.append("No evidence of distant metastasis")
            return "cM0", reasons

    for kw in m1_keywords:
        if kw in text:
            reasons.append("Distant metastasis present")
            return "cM1", reasons

    reasons.append("No evidence of distant metastasis")
    return "cM0", reasons


def determine_stage_group(ct: str, cn: str, cm: str) -> tuple:
    """
    Determine overall clinical stage group (AJCC 8th Ed).

    Stage I:    T1, N0, M0
    Stage II:   T2, N0, M0
    Stage III:  T3, N0, M0
    Stage IVA:  T1-T3, N1, M0 OR T4a, N0-N1, M0
    Stage IVB:  T4b, Any N, M0 OR Any T, N2-N3, M0
    Stage IVC:  Any T, Any N, M1
    """
    reasons = []

    if cm == "cM1":
        reasons.append("Stage IVC: Distant metastasis present")
        return "Stage IVC", reasons

    t_val = ct.replace("cT", "")
    n_val = cn.replace("cN", "")

    # Stage IVB: T4b with any N
    if t_val == "4b":
        reasons.append(f"Stage IVB: {ct} tumor invasion")
        return "Stage IVB", reasons

    # Stage IVB: N2 or N3 with any T (including TX)
    if n_val in ["2a", "2b", "2c", "3a", "3b"]:
        reasons.append(f"Stage IVB: {cn} nodal disease")
        return "Stage IVB", reasons

    # Stage IVA: T4a, N0-N1
    if t_val == "4a" and n_val in ["0", "1"]:
        reasons.append(f"Stage IVA: {ct} with {cn}")
        return "Stage IVA", reasons

    # Stage IVA: T1-T3, N1
    if t_val in ["1", "2", "3"] and n_val == "1":
        reasons.append(f"Stage IVA: {ct} with {cn}")
        return "Stage IVA", reasons

    # TX with N1 also upstages to IVA
    if t_val == "X" and n_val == "1":
        reasons.append(f"Stage IVA: {ct} with {cn} nodal disease")
        return "Stage IVA", reasons

    # Stage III: T3, N0
    if t_val == "3" and n_val == "0":
        reasons.append(f"Stage III: {ct} {cn} {cm}")
        return "Stage III", reasons

    # Stage II: T2, N0
    if t_val == "2" and n_val == "0":
        reasons.append(f"Stage II: {ct} {cn} {cm}")
        return "Stage II", reasons

    # Stage I: T1, N0
    if t_val == "1" and n_val == "0":
        reasons.append(f"Stage I: {ct} {cn} {cm}")
        return "Stage I", reasons

    reasons.append(f"Cannot determine stage group for {ct} {cn} {cm}")
    return "Stage Unknown", reasons


async def main(patient_id: str):
    """Main function to calculate major salivary gland cancer clinical staging."""
    data = await query_patient_data(patient_id)
    all_text = collect_all_text(data)

    print(f"[DEBUG] Text length: {len(all_text)}", file=sys.stderr)
    print(f"[DEBUG] Text preview: {all_text[:300]}...", file=sys.stderr)

    ct, t_reasons = determine_ct(all_text)
    cn, n_reasons = determine_cn(all_text)
    cm, m_reasons = determine_cm(all_text)
    stage, stage_reasons = determine_stage_group(ct, cn, cm)

    resectability = "Unresectable (cT4b: carotid encasement >270°)" if ct == "cT4b" else "Potentially resectable"

    result = {
        "patient_id": patient_id,
        "cancer_type": "Major Salivary Gland",
        "staging_system": "AJCC 8th Edition (2017)",
        "clinical_T_category": ct,
        "T_reasoning": t_reasons,
        "clinical_N_category": cn,
        "N_reasoning": n_reasons,
        "clinical_M_category": cm,
        "M_reasoning": m_reasons,
        "clinical_stage_group": stage,
        "stage_reasoning": stage_reasons,
        "resectability": resectability,
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Major Salivary Gland Cancer (Clinical) - AJCC 8th Edition cTNM Staging"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient identifier in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
