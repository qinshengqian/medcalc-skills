#!/usr/bin/env python3
"""
Laryngeal Cancer: Glottis (Clinical) TNM Staging Calculator
AJCC Cancer Staging Manual, 8th Edition (2017)

Determines clinical T, N, M categories and overall stage group
for glottic laryngeal carcinoma based on EHR data.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query},
    )
    def deep_extract(obj):
        """Recursively extract list of dicts from nested structures."""
        if isinstance(obj, str):
            try:
                parsed = json.loads(obj)
                return deep_extract(parsed)
            except (json.JSONDecodeError, TypeError):
                return []
        if isinstance(obj, list):
            # Check for SQL wrapper pattern: [{"sql_id": 0, "result": [...]}]
            if len(obj) > 0 and isinstance(obj[0], dict) and "sql_id" in obj[0] and "result" in obj[0]:
                # Unwrap: combine all result arrays from each sql_id group
                all_rows = []
                for item in obj:
                    if isinstance(item, dict) and "result" in item:
                        inner = item["result"]
                        if isinstance(inner, list):
                            all_rows.extend(inner)
                        elif isinstance(inner, dict):
                            all_rows.append(inner)
                return all_rows
            # Check if it's a list of data dicts
            if all(isinstance(item, dict) for item in obj):
                return obj
            return obj
        if isinstance(obj, dict):
            # Try common wrapper keys
            for key in ["result", "data", "rows", "results"]:
                if key in obj:
                    return deep_extract(obj[key])
            # If it looks like a data row itself
            return [obj]
        return []
    
    extracted = deep_extract(result)
    return extracted


def determine_t_stage(
    laryngoscopy_findings: str,
    ct_findings: str,
    panendoscopy_findings: str,
    physical_exam_glottis: str,
) -> str:
    """
    Determine clinical T stage for glottic laryngeal cancer.

    T1  – Tumor limited to vocal cord(s) with normal mobility
    T1a – Limited to one vocal cord
    T1b – Involves both vocal cords
    T2  – Extends to supraglottis and/or subglottis, and/or impaired cord mobility
    T3  – Limited to larynx with vocal cord fixation and/or invades paraglottic space
          or inner cortex of thyroid cartilage
    T4a – Invades through outer cortex of thyroid cartilage and/or tissues beyond larynx
    T4b – Invades prevertebral space, encases carotid artery, or invades mediastinal structures
    T0  – No evidence of primary tumor
    Tis – Carcinoma in situ
    TX  – Cannot be assessed
    """
    combined = " ".join(
        [laryngoscopy_findings, ct_findings, panendoscopy_findings, physical_exam_glottis]
    ).lower()

    # Check for very advanced local disease first (T4b)
    if any(
        kw in combined
        for kw in ["prevertebral", "encases carotid", "encasement of carotid", "mediastinal"]
    ):
        return "T4b"

    # Check for moderately advanced local disease (T4a)
    if any(
        kw in combined
        for kw in [
            "outer cortex of thyroid cartilage",
            "through the thyroid cartilage",
            "invades trachea",
            "invades soft tissue",
            "extrinsic muscle of the tongue",
            "strap muscle",
            "invades thyroid",
            "invades esophagus",
            "beyond the larynx",
        ]
    ):
        return "T4a"

    # Check for T3: vocal cord fixation and/or paraglottic/inner cortex
    has_fixation = any(
        kw in combined
        for kw in ["vocal cord fixation", "fixed vocal cord", "cord fixation", "fixed cord"]
    )
    has_paraglottic = any(kw in combined for kw in ["paraglottic", "para-glottic"])
    has_inner_cortex = any(
        kw in combined
        for kw in ["inner cortex", "inner cortex of thyroid cartilage"]
    )
    if has_fixation or has_paraglottic or has_inner_cortex:
        return "T3"

    # Check for T2: extends to supraglottis/subglottis, and/or impaired mobility
    has_impaired_mobility = any(
        kw in combined
        for kw in ["impaired vocal cord mobility", "impaired cord mobility", "impaired mobility"]
    )
    extends_supraglottis = any(
        kw in combined
        for kw in ["extends to supraglottis", "extension to supraglottis", "supraglottic extension"]
    )
    extends_subglottis = any(
        kw in combined
        for kw in ["extends to subglottis", "extension to subglottis", "subglottic extension"]
    )
    if has_impaired_mobility or extends_supraglottis or extends_subglottis:
        return "T2"

    # Check for T1: tumor limited to vocal cord(s) with normal mobility
    has_tumor_cord = any(
        kw in combined
        for kw in [
            "tumor limited to the vocal cord",
            "tumor limited to vocal cord",
            "mass on vocal cord",
            "lesion on vocal cord",
            "lesion on the vocal cord",
            "tumor on vocal cord",
            "tumor involving vocal cord",
            "vocal cord tumor",
            "vocal cord lesion",
            "vocal cord mass",
        ]
    )
    # Also check for explicit T1a/T1b descriptions
    both_cords = any(
        kw in combined
        for kw in [
            "both vocal cords",
            "bilateral vocal cord",
            "involves both vocal cords",
        ]
    )
    one_cord = any(
        kw in combined
        for kw in [
            "one vocal cord",
            "unilateral vocal cord",
            "single vocal cord",
            "limited to one vocal cord",
        ]
    )

    if has_tumor_cord:
        if both_cords:
            return "T1b"
        elif one_cord:
            return "T1a"
        else:
            return "T1"

    # Check for carcinoma in situ
    if any(kw in combined for kw in ["carcinoma in situ", "cis", "tis"]):
        return "Tis"

    # No evidence of primary tumor in glottis
    no_lesion = any(
        kw in combined
        for kw in [
            "no mucosal lesion",
            "no visible mucosal lesion",
            "no visible lesion",
            "no mass",
            "no mucosal mass",
            "no discrete mucosal mass",
            "no evidence of primary",
            "no primary",
            "normal glottis",
            "glottis normal",
            "vocal cords normal",
            "no glottic lesion",
            "no lesion",
        ]
    )
    if no_lesion:
        return "T0"

    return "TX"


def determine_n_stage(
    node_findings: str,
    largest_node_cm: float,
    laterality: str,
    ene_status: str,
) -> str:
    """
    Determine clinical N stage for laryngeal cancer (AJCC 8th ed.).

    N0  – No regional nodal metastasis
    N1  – Single ipsilateral node ≤3 cm, ENE-
    N2a – Single ipsilateral node >3 cm but ≤6 cm, ENE-
    N2b – Multiple ipsilateral nodes ≤6 cm, ENE-
    N2c – Bilateral/contralateral nodes ≤6 cm, ENE-
    N3a – Node >6 cm, ENE-
    N3b – Any node with clinically overt ENE
    """
    combined = " ".join([node_findings, laterality, ene_status]).lower()

    # Check for ENE positive first
    has_ene = any(
        kw in combined
        for kw in [
            "extranodal extension",
            "extracapsular extension",
            "extracapsular spread",
            "ene positive",
            "ene+",
            "overt extranodal",
            "clinically overt extranodal extension",
        ]
    )
    no_ene = any(
        kw in combined
        for kw in [
            "no extranodal extension",
            "no radiographic extranodal",
            "no radiologic extranodal",
            "ene negative",
            "ene-",
            "without extranodal",
            "no extracapsular",
        ]
    )

    ene_positive = has_ene and not no_ene

    # Check for any nodal metastasis
    no_nodes = any(
        kw in combined
        for kw in ["no nodal metastasis", "no lymph node metastasis", "n0", "no nodal disease", "no adenopathy"]
    )

    has_nodes = any(
        kw in combined
        for kw in [
            "node positive",
            "nodal metastasis",
            "lymph node metastasis",
            "positive node",
            "malignant node",
            "metastatic carcinoma",
            "metastatic to node",
            "nodes positive",
            "nodes malignant",
        ]
    )

    if no_nodes and not has_nodes:
        return "N0"

    if ene_positive:
        return "N3b"

    if largest_node_cm > 6:
        return "N3a"

    is_bilateral = any(
        kw in combined
        for kw in ["bilateral", "contralateral"]
    )
    is_multiple_ipsilateral = any(
        kw in combined
        for kw in [
            "multiple ipsilateral",
            "multiple right",
            "multiple left",
            "multiple level ii",
            "multiple level iii",
            "multiple nodes",
            "multiple lymph nodes",
        ]
    )
    is_single_ipsilateral = any(
        kw in combined
        for kw in ["single ipsilateral", "single node", "one node"]
    )

    if is_bilateral or "contralateral" in combined:
        return "N2c"

    if is_multiple_ipsilateral:
        return "N2b"

    if largest_node_cm > 3:
        return "N2a"

    if largest_node_cm > 0 and largest_node_cm <= 3:
        return "N1"

    # If has_nodes but details unclear
    if has_nodes:
        return "N1"  # default to most conservative

    return "N0"


def determine_m_stage(findings: str) -> str:
    """
    Determine clinical M stage.
    M0 – No distant metastasis
    M1 – Distant metastasis
    """
    findings_lower = findings.lower()

    has_distant_mets = any(
        kw in findings_lower
        for kw in [
            "distant metastasis",
            "distant metastases",
            "distant disease",
            "m1",
            "lung metastasis",
            "liver metastasis",
            "bone metastasis",
            "brain metastasis",
        ]
    )
    no_distant_mets = any(
        kw in findings_lower
        for kw in [
            "no distant metastasis",
            "no distant metastases",
            "no distant hypermetabolic",
            "no distant disease",
            "m0",
            "no evidence of distant",
            "no evidence of metastatic disease",
            "no pulmonary nodules",
            "no intrathoracic metastatic",
        ]
    )

    if has_distant_mets and not no_distant_mets:
        return "M1"
    if no_distant_mets:
        return "M0"

    return "M0"


def determine_stage_group(t_stage: str, n_stage: str, m_stage: str) -> str:
    """
    Determine AJCC 8th edition stage group for glottic laryngeal cancer.
    """
    if m_stage == "M1":
        return "IVC"

    # Parse N stage number for comparison
    n_num = 0
    if n_stage.startswith("N"):
        n_str = n_stage[1:]
        if n_str.startswith("3"):
            n_num = 3
        elif n_str.startswith("2"):
            n_num = 2
        elif n_str.startswith("1"):
            n_num = 1
        else:
            n_num = 0

    # Parse T stage
    t_val = t_stage

    if t_val == "T4b":
        return "IVB"

    if n_num == 3:
        return "IVB"

    if t_val == "T4a":
        if n_num <= 1:
            return "IVA"
        elif n_num == 2:
            return "IVA"

    # T1, T2, T3, T0, Tis
    if n_num == 2:
        return "IVA"

    if t_val in ["T3"]:
        if n_num == 0:
            return "III"
        elif n_num == 1:
            return "III"

    if t_val in ["T2"]:
        if n_num == 0:
            return "II"
        elif n_num == 1:
            return "III"

    if t_val in ["T1", "T1a", "T1b"]:
        if n_num == 0:
            return "I"
        elif n_num == 1:
            return "III"

    if t_val == "Tis":
        if n_num == 0:
            return "0"

    # T0 – no primary found; N stage drives staging
    if t_val == "T0":
        if n_num == 0:
            return "I"
        elif n_num == 1:
            return "III"
        elif n_num == 2:
            return "IVA"
        elif n_num == 3:
            return "IVB"

    # TX – unknown primary; similar to T0
    if t_val == "TX":
        if n_num == 0:
            return "I"
        elif n_num == 1:
            return "III"
        elif n_num == 2:
            return "IVA"
        elif n_num == 3:
            return "IVB"

    return "Unknown"


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ── Fetch admission record for physical exam and laryngoscopy ──
        adm_query = f"""
        SELECT physical_examination, special_examination, accessory_examination
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        """
        adm_rows = await execute_sql(manager, adm_query)
        physical_exam = ""
        special_exam = ""
        accessory_exam = ""
        if adm_rows:
            row = adm_rows[0]
            physical_exam = row.get("physical_examination", "") or ""
            special_exam = row.get("special_examination", "") or ""
            accessory_exam = row.get("accessory_examination", "") or ""

        # ── Fetch examination reports (CT, laryngoscopy, PET/CT, panendoscopy) ──
        exam_query = f"""
        SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        """
        exam_rows = await execute_sql(manager, exam_query)

        ct_findings = ""
        pet_findings = ""
        laryngoscopy_findings = ""
        panendoscopy_findings = ""
        chest_ct_findings = ""

        for row in exam_rows:
            exam_type = (row.get("exam_type", "") or "").lower()
            item_name = (row.get("exam_item_name", "") or "").lower()
            findings = row.get("exam_findings", "") or ""
            conclusion = row.get("exam_conclusion", "") or ""
            combined_f = f"{findings} {conclusion}"

            if "ct" in exam_type and "neck" in item_name:
                ct_findings = combined_f
            elif "ct" in exam_type and "chest" in item_name:
                chest_ct_findings = combined_f
            elif "pet" in exam_type:
                pet_findings = combined_f
            elif "endoscopy" in exam_type or "panendoscopy" in item_name:
                panendoscopy_findings = combined_f
            elif "laryngoscopy" in exam_type or "laryngoscopy" in item_name:
                laryngoscopy_findings = combined_f

        # Also check special_exam for laryngoscopy
        if not laryngoscopy_findings and "laryngoscopy" in special_exam.lower():
            laryngoscopy_findings = special_exam

        # ── Determine T Stage ──
        t_stage = determine_t_stage(
            laryngoscopy_findings=laryngoscopy_findings,
            ct_findings=ct_findings,
            panendoscopy_findings=panendoscopy_findings,
            physical_exam_glottis=physical_exam,
        )

        # ── Determine N Stage ──
        # Gather nodal info from all sources
        node_sources = f"{physical_exam} {special_exam} {ct_findings} {pet_findings} {panendoscopy_findings}"

        # Try to extract largest node size from text
        # Look specifically for node-related size mentions
        largest_node_cm = 0.0

        # Pattern: look for size near "node" or "cm" in nodal context
        # Avoid matching blood pressure (mmHg), BMI, etc.

        # Extract cm measurements that appear near node-related keywords
        # e.g., "nodes, largest 2.4 cm" or "node up to 2.5 cm"
        node_size_patterns_cm = re.findall(
            r'(?:node[sd]?|lymph|adenopathy|hilar|hilum)[^.]*(\d+\.?\d*)\s*cm',
            node_sources,
            re.IGNORECASE,
        )
        # Also match pattern: "largest X cm" or "up to X cm" near node context
        node_size_patterns_cm2 = re.findall(
            r'(?:largest|up to|measuring|measured)\s*(\d+\.?\d*)\s*cm',
            node_sources,
            re.IGNORECASE,
        )
        node_size_patterns_cm.extend(node_size_patterns_cm2)

        # Extract mm measurements near node context (but exclude mmHg)
        node_size_patterns_mm = re.findall(
            r'(?:node[sd]?|lymph|adenopathy)[^.]*?(\d+\.?\d*)\s*mm(?!Hg|hg)',
            node_sources,
            re.IGNORECASE,
        )
        # Also look for specific node measurements in mm not near Hg
        node_size_patterns_mm2 = re.findall(
            r'(?:measuring|measured|largest|up to)\s*(\d+\.?\d*)\s*mm(?!Hg|hg)',
            node_sources,
            re.IGNORECASE,
        )
        node_size_patterns_mm.extend(node_size_patterns_mm2)

        for val_str in node_size_patterns_cm:
            try:
                val = float(val_str)
                # Reasonable node size: 0.1-6 cm (nodes >6 cm are N3a but we still record them)
                if 0.1 <= val <= 15 and val > largest_node_cm:
                    largest_node_cm = val
            except ValueError:
                pass
        for val_str in node_size_patterns_mm:
            try:
                val = float(val_str) / 10.0  # convert mm to cm
                if 0.1 <= val <= 15 and val > largest_node_cm:
                    largest_node_cm = val
            except ValueError:
                pass

        # Fallback: if no node-specific sizes found, look for cm measurements
        # in sections clearly about nodes (after "node" mentions)
        if largest_node_cm == 0.0:
            # Try a broader pattern for "X cm" near node mentions
            for match in re.finditer(r'node[sd]?[^.]{0,100}(\d+\.?\d*)\s*cm', node_sources, re.IGNORECASE):
                try:
                    val = float(match.group(1))
                    if 0.1 <= val <= 15 and val > largest_node_cm:
                        largest_node_cm = val
                except ValueError:
                    pass

        # Determine laterality
        laterality = ""
        if "right" in node_sources.lower() or "ipsilateral" in node_sources.lower():
            laterality = "ipsilateral"
        if "bilateral" in node_sources.lower():
            laterality = "bilateral"
        if "contralateral" in node_sources.lower():
            laterality = "contralateral"

        ene_status = node_sources

        n_stage = determine_n_stage(
            node_findings=node_sources,
            largest_node_cm=largest_node_cm,
            laterality=laterality,
            ene_status=ene_status,
        )

        # ── Determine M Stage ──
        m_sources = f"{pet_findings} {chest_ct_findings} {accessory_exam}"
        m_stage = determine_m_stage(m_sources)

        # ── Determine Stage Group ──
        stage_group = determine_stage_group(t_stage, n_stage, m_stage)

        # ── Output Results ──
        result = {
            "patient_id": patient_id,
            "calculator": "Laryngeal Cancer: Glottis (Clinical)",
            "T_stage": t_stage,
            "N_stage": n_stage,
            "M_stage": m_stage,
            "AJCC_stage_group": stage_group,
            "details": {
                "laryngoscopy_findings": laryngoscopy_findings[:200] if laryngoscopy_findings else "Not available",
                "ct_neck_findings": ct_findings[:200] if ct_findings else "Not available",
                "panendoscopy_findings": panendoscopy_findings[:200] if panendoscopy_findings else "Not available",
                "physical_exam_glottis": physical_exam[:200] if physical_exam else "Not available",
                "largest_node_cm": largest_node_cm,
                "laterality": laterality,
                "ene_status": "negative" if "no extranodal" in node_sources.lower() or "no radiographic extranodal" in node_sources.lower() else "assessed from imaging",
            },
        }

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Laryngeal Cancer: Glottis (Clinical) TNM Staging Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
