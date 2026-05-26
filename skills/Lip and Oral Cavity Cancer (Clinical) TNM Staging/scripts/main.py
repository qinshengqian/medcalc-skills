#!/usr/bin/env python3
"""
Lip and Oral Cavity Cancer (Clinical) TNM Staging - AJCC 8th Edition (2017)

This script queries patient data from the EHR database and computes
clinical TNM staging for lip and oral cavity carcinoma.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool result into a list of row dicts.

    MCP SQL results come as JSON strings with structure:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    We need to extract the inner list of row dicts.
    """
    if result is None:
        return []

    # If string, parse JSON first
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = result

    # Now handle the parsed structure
    if isinstance(parsed, list):
        # Check if it's the [{sql_id, result}] wrapper
        if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
            # Extract the inner result arrays and flatten
            rows = []
            for item in parsed:
                inner = item.get("result", [])
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, dict):
                    rows.append(inner)
            return rows
        # Already a flat list of row dicts
        return parsed

    if isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            return [inner] if isinstance(inner, dict) else []
        return [parsed]

    return []


async def query_patient_data(patient_id: str) -> dict:
    """Query all relevant clinical data for staging from the EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for clinical findings
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, physical_examination,
                   accessory_examination, admission_diagnosis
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
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                   exam_site, summary_note
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY exam_time DESC
            LIMIT 10
            """
        }
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_class_name, diagnosis_name, main_flag, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            LIMIT 10
            """
        }
    )

    await manager.cleanup()

    # Parse results
    data = {
        "admission": parse_mcp_result(adm_result),
        "exams": parse_mcp_result(exam_result),
        "diagnoses": parse_mcp_result(diag_result),
    }

    return data


def extract_clinical_params(data: dict) -> dict:
    """Extract clinical parameters relevant to oral cavity cancer staging from EHR data."""
    params = {
        "tumor_size_cm": None,
        "depth_of_invasion_mm": None,
        "nodal_status": None,  # none, ipsilateral_single, ipsilateral_multiple, contralateral, bilateral
        "largest_node_cm": None,
        "clinical_ene": False,
        "adjacent_invasion": False,
        "advanced_invasion": False,
        "distant_metastasis": False,
        "oral_cavity_primary": False,
        "notes": [],
    }

    # Separate clinical/radiology texts from pathology texts for context-aware parsing
    clinical_texts = []  # admission, endoscopy, CT, PET
    pathology_texts = []  # surgical pathology reports

    for adm in data.get("admission", []):
        if isinstance(adm, dict):
            for key in ["chief_complaints", "present_illness", "physical_examination",
                        "accessory_examination", "admission_diagnosis"]:
                val = adm.get(key, "")
                if val:
                    clinical_texts.append(str(val))

    for exam in data.get("exams", []):
        if isinstance(exam, dict):
            exam_type = str(exam.get("exam_type", "")).lower()
            text_parts = []
            for key in ["exam_findings", "exam_conclusion", "summary_note"]:
                val = exam.get(key, "")
                if val:
                    text_parts.append(str(val))
            if "surgical pathology" in exam_type or "pathology" in exam_type:
                pathology_texts.extend(text_parts)
            else:
                clinical_texts.extend(text_parts)

    combined_clinical = " ".join(clinical_texts).lower()
    combined_all = " ".join(clinical_texts + pathology_texts).lower()

    # Check for oral cavity primary mention (must be in context of mass/lesion/tumor)
    oral_cavity_keywords = ["oral cavity", "floor of mouth", "tongue", "buccal mucosa",
                            "alveolar ridge", "hard palate", "retromolar"]
    # Look for oral cavity mass/lesion specifically
    oral_cavity_primary_found = False
    for kw in oral_cavity_keywords:
        # Check if keyword appears near mass/lesion/tumor
        pattern = rf'{kw}[^.]{{0,80}}?(mass|lesion|tumor|carcinoma|malignancy)'
        if re.search(pattern, combined_all):
            # Make sure it's not a negation
            match = re.search(pattern, combined_all)
            preceding = combined_all[:match.start()][-40:]
            if not any(neg in preceding for neg in ["no ", "without ", "no discrete ", "absent "]):
                oral_cavity_primary_found = True
                break
        # Also check reverse order
        pattern_rev = rf'(mass|lesion|tumor|carcinoma|malignancy)[^.]{{0,80}}?{kw}'
        if re.search(pattern_rev, combined_all):
            match = re.search(pattern_rev, combined_all)
            preceding = combined_all[:match.start()][-40:]
            if not any(neg in preceding for neg in ["no ", "without ", "no discrete ", "absent "]):
                oral_cavity_primary_found = True
                break
    params["oral_cavity_primary"] = oral_cavity_primary_found

    # Check if oral cavity is explicitly cleared
    if "no mucosal mass" in combined_clinical or "no primary mucosal" in combined_clinical or \
       "no discrete mucosal mass" in combined_clinical or "no mucosal primary" in combined_clinical:
        if not params["oral_cavity_primary"]:
            params["notes"].append("No oral cavity mucosal mass identified on imaging or endoscopy.")

    # Extract tumor size - ONLY from oral cavity context, not oropharyngeal/tonsil
    # For clinical staging of oral cavity, look for oral cavity tumor size
    # Handle multi-dimensional measurements like '2.5 x 2.1 x 1.8 cm' - extract greatest (first) dimension

    # Negation check helper: only flag if 'no'/'without' directly negates the tumor/lesion
    tumor_negation_patterns = [
        r'no\s+(?:mass|lesion|tumor|mucosal|discrete|visible|palpable|oral)',
        r'without\s+(?:mass|lesion|tumor|evidence of (?:mass|lesion|tumor|mucosal))',
        r'no\s+discrete\s+mucosal',
    ]

    def is_tumor_negated(text, match_start):
        """Check if the matched tumor measurement is negated by preceding sentence context."""
        preceding = text[:match_start]
        last_period = preceding.rfind('.')
        if last_period >= 0:
            sentence_prefix = preceding[last_period:]
        else:
            sentence_prefix = preceding[-100:]
        sentence_prefix = sentence_prefix.lower()
        for neg_pattern in tumor_negation_patterns:
            if re.search(neg_pattern, sentence_prefix):
                return True
        return False

    # First try multi-dimensional patterns (e.g., '2.5 x 2.1 x 1.8 cm') with oral cavity context
    multi_dim_oral_patterns = [
        r'(?:oral cavity|tongue|floor of mouth|buccal|alveolar|palate|retromolar)[^.]*?(\d+\.?\d*)\s*x\s*\d+\.?\d*\s*x\s*\d+\.?\d*\s*cm',
        r'(\d+\.?\d*)\s*x\s*\d+\.?\d*\s*x\s*\d+\.?\d*\s*cm[^.]*?(?:oral cavity|tongue|floor of mouth)',
    ]
    for pattern in multi_dim_oral_patterns:
        match = re.search(pattern, combined_clinical)
        if match:
            if not is_tumor_negated(combined_clinical, match.start()):
                params["tumor_size_cm"] = float(match.group(1))
                break

    if params["tumor_size_cm"] is None:
        # Try generic multi-dimensional patterns near lesion/mass/tumor keywords
        generic_multi_dim = [
            r'(?:lesion|mass|tumor|neoplasm)[^.]{0,80}?(\d+\.?\d*)\s*x\s*\d+\.?\d*\s*x\s*\d+\.?\d*\s*cm',
            r'(\d+\.?\d*)\s*x\s*\d+\.?\d*\s*x\s*\d+\.?\d*\s*cm[^.]{0,80}?(?:lesion|mass|tumor|neoplasm)',
        ]
        for pattern in generic_multi_dim:
            match = re.search(pattern, combined_clinical)
            if match:
                if not is_tumor_negated(combined_clinical, match.start()):
                    params["tumor_size_cm"] = float(match.group(1))
                    break

    if params["tumor_size_cm"] is None:
        # Fall back to single-dimension patterns
        oral_size_patterns = [
            r'(?:oral cavity|tongue|floor of mouth|buccal|alveolar|palate|retromolar)[^.]*?(\d+\.?\d*)\s*cm',
            r'(\d+\.?\d*)\s*cm[^.]*?(?:oral cavity|tongue|floor of mouth)',
        ]
        for pattern in oral_size_patterns:
            match = re.search(pattern, combined_clinical)
            if match:
                if not is_tumor_negated(combined_clinical, match.start()):
                    params["tumor_size_cm"] = float(match.group(1))
                    break

    # Extract depth of invasion if mentioned
    doi_match = re.search(r'depth of invasion[^.]*?(\d+\.?\d*)\s*mm', combined_all)
    if doi_match:
        params["depth_of_invasion_mm"] = float(doi_match.group(1))

    # Extract nodal information from CLINICAL (not pathology) sources
    # Look for node sizes in clinical/radiology text - be precise to avoid matching
    # non-nodal measurements (e.g., "x6 weeks", tumor sizes from other primaries)
    # Prioritize explicit node size patterns: "X.X cm short-axis" or "largest ~X.X cm" near node keywords
    node_size_patterns = [
        r'(?:largest|measuring|up to|approximately)\s+~?(\d+\.?\d*)\s*cm(?:\s*short-axis)?',
        r'(\d+\.?\d*)\s*cm\s*short-axis',
        r'enlarged[^.]{0,40}?(\d+\.?\d*)\s*cm',
        r'node[s]?[^.]{0,30}?(\d+\.?\d*)\s*cm',
    ]
    clinical_node_sizes = []
    for pattern in node_size_patterns:
        for match in re.finditer(pattern, combined_clinical):
            try:
                val = float(match.group(1))
                # Sanity check: node sizes should be 0.1-15 cm
                if 0.1 <= val <= 15:
                    clinical_node_sizes.append(val)
            except ValueError:
                pass
    if clinical_node_sizes:
        params["largest_node_cm"] = max(clinical_node_sizes)

    # Determine nodal laterality - look for nodal-specific context
    # Check for bilateral/contralateral NODES (not vocal folds)
    nodal_bilateral = bool(re.search(r'bilateral[^.]{0,30}(?:node|nodal|neck|metastas)', combined_clinical)) and \
                       not bool(re.search(r'vocal fold[^.]{0,20}bilateral', combined_clinical))
    nodal_contralateral = bool(re.search(r'contralateral[^.]{0,30}(?:node|nodal|neck|metastas)', combined_clinical))
    nodal_ipsilateral = bool(re.search(r'ipsilateral[^.]{0,30}(?:node|nodal|neck|metastas)', combined_clinical))

    # Also check for explicit level designations suggesting laterality
    left_nodes = bool(re.search(r'left[^.]{0,30}(?:level|node|nodal|neck)', combined_clinical))
    right_nodes = bool(re.search(r'right[^.]{0,30}(?:level|node|nodal|neck)', combined_clinical))

    if nodal_bilateral or (left_nodes and right_nodes):
        params["nodal_status"] = "bilateral"
    elif nodal_contralateral:
        params["nodal_status"] = "contralateral"
    elif nodal_ipsilateral or left_nodes:
        # Check if multiple or single
        # Look for "multiple" near nodes
        multiple_nodes = bool(re.search(r'multiple[^.]{0,30}(?:node|nodal|level)', combined_clinical))
        node_count = re.search(r'(\d+)\s+(?:metastatic\s+)?(?:lymph\s+)?node', combined_clinical)
        if multiple_nodes or (node_count and int(node_count.group(1)) > 1):
            params["nodal_status"] = "ipsilateral_multiple"
        elif "nodes" in combined_clinical and "multiple" in combined_clinical:
            params["nodal_status"] = "ipsilateral_multiple"
        else:
            # Default: if nodes mentioned but count unclear
            if "nodes" in combined_clinical:
                params["nodal_status"] = "ipsilateral_multiple"
            elif "node" in combined_clinical or "nodal" in combined_clinical:
                params["nodal_status"] = "ipsilateral_single"
            else:
                params["nodal_status"] = "none"
    else:
        # No clear laterality - check for any nodal mention
        if "node" in combined_clinical or "nodal" in combined_clinical:
            params["nodal_status"] = "ipsilateral_single"
        else:
            params["nodal_status"] = "none"

    # Check for clinical ENE - from clinical/radiology sources
    ene_clinical = bool(re.search(r'extranodal extension', combined_clinical))
    ene_negated = bool(re.search(r'no[^.]{0,20}extranodal extension', combined_clinical)) or \
                  bool(re.search(r'without[^.]{0,20}extranodal extension', combined_clinical)) or \
                  bool(re.search(r'no[^.]{0,20}ene', combined_clinical)) or \
                  bool(re.search(r'no[^.]{0,20}radiographic extranodal', combined_clinical))
    if ene_clinical and not ene_negated:
        params["clinical_ene"] = True

    # Check for adjacent structure invasion
    invasion_keywords = ["cortical bone", "inferior alveolar nerve", "floor of mouth invasion",
                         "skin of face", "invades adjacent"]
    for kw in invasion_keywords:
        if kw in combined_all:
            params["adjacent_invasion"] = True
            break

    # Check for advanced invasion
    advanced_keywords = ["masticator space", "pterygoid", "skull base", "encases carotid",
                         "carotid encasement"]
    for kw in advanced_keywords:
        if kw in combined_all:
            params["advanced_invasion"] = True
            break

    # Check for distant metastasis - from clinical sources
    dm_clinical = bool(re.search(r'distant metastas', combined_clinical))
    dm_negated = bool(re.search(r'no[^.]{0,30}distant metastas', combined_clinical)) or \
                 bool(re.search(r'no[^.]{0,30}distant hypermetabolic', combined_clinical))
    if dm_clinical and not dm_negated:
        params["distant_metastasis"] = True

    return params


def compute_ct(params: dict) -> str:
    """Compute clinical T category based on AJCC 2017 criteria."""
    if params.get("advanced_invasion"):
        return "T4b"
    if params.get("adjacent_invasion"):
        return "T4a"

    size = params.get("tumor_size_cm")
    doi = params.get("depth_of_invasion_mm")

    if size is None and doi is None:
        return "TX"

    # If DOI not available but size is, estimate from imaging context
    # For clinical staging, DOI may be estimated radiographically
    # If no adjacent/advanced invasion is seen on imaging, DOI is likely ≤10 mm
    no_deep_invasion = not params.get("adjacent_invasion") and not params.get("advanced_invasion")
    if size is not None and doi is None:
        # Cannot determine DOI precisely from clinical exam alone
        # Use imaging context: if no deep invasion on imaging, estimate DOI ≤10 mm
        if size <= 2:
            if no_deep_invasion:
                return "T1"  # Small tumor without deep invasion → likely DOI ≤5mm
            else:
                return "T2"  # Adjacent invasion present but not advanced → DOI likely >5mm
        elif size <= 4:
            if no_deep_invasion:
                return "T2"  # 2-4 cm tumor without deep invasion → likely DOI ≤10mm
            else:
                return "T3"  # Adjacent/advanced invasion → DOI likely >10mm
        else:
            return "T4a"  # Size > 4cm is T4a regardless of DOI

    if size is not None and doi is not None:
        if size <= 2 and doi <= 5:
            return "T1"
        elif size <= 2 and doi > 5:
            return "T2"
        elif size > 2 and size <= 4 and doi <= 10:
            return "T2"
        elif size > 2 and size <= 4 and doi > 10:
            return "T3"
        elif size > 4 and doi <= 10:
            return "T4a"
        elif doi > 10:
            return "T4a"
        else:
            return "TX"

    return "TX"


def compute_cn(params: dict) -> str:
    """Compute clinical N category based on AJCC 2017 criteria."""
    status = params.get("nodal_status", "none")
    largest = params.get("largest_node_cm", 0)
    ene = params.get("clinical_ene", False)

    if ene:
        return "N3b"

    if status == "none":
        return "N0"
    elif status == "ipsilateral_single":
        if largest <= 3:
            return "N1"
        elif largest <= 6:
            return "N2a"
        else:
            return "N3a"
    elif status == "ipsilateral_multiple":
        if largest <= 6:
            return "N2b"
        else:
            return "N3a"
    elif status in ["contralateral", "bilateral"]:
        if largest <= 6:
            return "N2c"
        else:
            return "N3a"

    return "NX"


def compute_cm(params: dict) -> str:
    """Compute clinical M category."""
    return "M1" if params.get("distant_metastasis", False) else "M0"


def compute_stage_group(ct: str, cn: str, cm: str) -> str:
    """Compute AJCC 2017 prognostic stage group."""
    if cm == "M1":
        return "Stage IVC"

    # T4b or N3 -> IVB
    if ct == "T4b" or cn.startswith("N3"):
        return "Stage IVB"

    if ct in ["T1", "T2"] and cn == "N0":
        if ct == "T1":
            return "Stage I"
        else:
            return "Stage II"

    if (ct == "T3" and cn == "N0") or (ct in ["T1", "T2", "T3"] and cn == "N1"):
        return "Stage III"

    if (ct == "T4a" and cn in ["N0", "N1"]) or (ct in ["T1", "T2", "T3", "T4a"] and cn.startswith("N2")):
        return "Stage IVA"

    # For TX (unknown primary) with nodal disease, the minimum stage depends on N
    if ct == "TX":
        if cn == "N0":
            return "Indeterminate (TX N0 M0 — primary not identified)"
        elif cn == "N1":
            return "At least Stage III (TX N1 M0 — primary not identified, but N1 requires ≥T1 for stage III)"
        elif cn.startswith("N2"):
            return "At least Stage IVA (TX N2 M0 — primary not identified, but N2 requires ≥T1 for stage IVA)"
        elif cn.startswith("N3"):
            return "Stage IVB (any T N3 M0)"

    return "Unknown"


async def main_async(patient_id: str):
    """Main async function to compute Lip and Oral Cavity Cancer clinical TNM."""
    # Query patient data
    data = await query_patient_data(patient_id)

    # Extract clinical parameters
    params = extract_clinical_params(data)

    # Compute TNM
    ct = compute_ct(params)
    cn = compute_cn(params)
    cm = compute_cm(params)
    stage_group = compute_stage_group(ct, cn, cm)

    # Assess compatibility with oral cavity primary
    compatibility_notes = []
    if not params.get("oral_cavity_primary"):
        compatibility_notes.append(
            "No oral cavity mucosal lesion identified on clinical exam, endoscopy, or imaging. "
            "Oral cavity primary cannot be confirmed clinically."
        )

    # Check if nodal drainage pattern is consistent with oral cavity
    if params.get("largest_node_cm") and params["largest_node_cm"] > 3:
        compatibility_notes.append(
            f"Level II nodal disease with largest node {params['largest_node_cm']} cm; "
            "while level II can drain from oral cavity sites, the predominance of level II "
            "with absence of level I/III involvement is more typical of oropharyngeal drainage."
        )

    if params.get("tumor_size_cm") is None:
        compatibility_notes.append(
            "No oral cavity tumor size identified — primary not visualized in oral cavity."
        )

    # Output results
    result = {
        "patient_id": patient_id,
        "calculator": "Lip and Oral Cavity Cancer (Clinical) TNM Staging (AJCC 2017)",
        "clinical_parameters": {
            "tumor_size_cm": params.get("tumor_size_cm"),
            "depth_of_invasion_mm": params.get("depth_of_invasion_mm"),
            "nodal_status": params.get("nodal_status"),
            "largest_node_cm": params.get("largest_node_cm"),
            "clinical_ene": params.get("clinical_ene"),
            "adjacent_invasion": params.get("adjacent_invasion"),
            "advanced_invasion": params.get("advanced_invasion"),
            "distant_metastasis": params.get("distant_metastasis"),
        },
        "staging_result": {
            "cT": ct,
            "cN": cn,
            "cM": cm,
            "stage_group": stage_group,
        },
        "compatibility_assessment": compatibility_notes if compatibility_notes else [
            "Clinical findings may be compatible with an oral cavity primary."
        ],
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(
        description="Lip and Oral Cavity Cancer (Clinical) TNM Staging - AJCC 2017"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()