#!/usr/bin/env python3
"""
HPV-Mediated (p16+) Oropharyngeal Cancer - Pathological Staging Calculator
AJCC 8th Edition (2017)

Determines pathological TNM stage for HPV-mediated (p16-positive) oropharyngeal
squamous cell carcinoma based on surgical pathology data from the EHR.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def unwrap_mcp_result(raw_result):
    """Unwrap MCP SQL query result to get the actual data rows."""
    if raw_result is None:
        return []
    if isinstance(raw_result, list):
        if len(raw_result) > 0 and isinstance(raw_result[0], dict):
            if "sql_id" in raw_result[0]:
                inner = raw_result[0].get("result", [])
                if isinstance(inner, list):
                    return inner
                return []
            return raw_result
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
            return unwrap_mcp_result(parsed)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(raw_result, dict):
        if "result" in raw_result:
            return unwrap_mcp_result(raw_result["result"])
        return [raw_result]
    return []


async def query_patient_data(patient_id: str) -> dict:
    """Retrieve all relevant patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_source, diagnosis_time, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (diagnosis_name ILIKE '%tonsil%' OR diagnosis_name ILIKE '%oropharyn%'
                   OR diagnosis_name ILIKE '%p16%' OR diagnosis_name ILIKE '%HPV%'
                   OR diagnosis_name ILIKE '%neck%' OR diagnosis_name ILIKE '%node%'
                   OR diagnosis_name ILIKE '%squamous%' OR diagnosis_name ILIKE '%SCC%')
            ORDER BY diagnosis_time DESC
            """
        }
    )

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT admission_diagnosis, discharge_diagnosis, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC
            """
        }
    )

    anes_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT preoperative_diagnosis, propose_surgery_name, intraoperative_surgical_name
            FROM anethesia_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY anesthesia_start_time DESC
            """
        }
    )

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_report_name, test_item_name, test_result, sample_name, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (test_item_name ILIKE '%p16%' OR test_result ILIKE '%p16%'
                   OR test_item_name ILIKE '%HPV%' OR test_result ILIKE '%HPV%')
            ORDER BY report_time DESC
            """
        }
    )

    await manager.cleanup()

    return {
        "diagnoses": unwrap_mcp_result(diag_result),
        "exams": unwrap_mcp_result(exam_result),
        "admissions": unwrap_mcp_result(admit_result),
        "anesthesia": unwrap_mcp_result(anes_result),
        "labs": unwrap_mcp_result(lab_result),
    }


def determine_pt_category(tumor_size_cm, invasion_findings: str = "") -> str:
    """
    Determine pathological T category based on tumor size and local invasion.
    AJCC 8th Edition for HPV-mediated (p16+) oropharyngeal cancer.
    """
    t4_keywords = ['larynx', 'extrinsic muscle', 'medial pterygoid', 'hard palate',
                   'mandible', 'mandibular', 'skull base', 'lateral pterygoid',
                   'prevertebral', 'carotid encasement']
    invasion_lower = invasion_findings.lower()
    for keyword in t4_keywords:
        if keyword in invasion_lower:
            return 'pT4'

    if 'epiglottis' in invasion_lower and 'lingual' in invasion_lower:
        return 'pT3'

    if tumor_size_cm is not None:
        if tumor_size_cm > 4:
            return 'pT3'
        elif tumor_size_cm > 2:
            return 'pT2'
        else:
            return 'pT1'

    return 'pTX'


def determine_pn_category(num_positive_nodes: int, laterality: str,
                          max_node_size_cm=None,
                          ene_positive: bool = False) -> str:
    """
    Determine pathological N category based on nodal pathology.
    AJCC 8th Edition for HPV-mediated (p16+) oropharyngeal cancer.
    """
    if num_positive_nodes == 0:
        return 'pN0'

    if ene_positive:
        if max_node_size_cm and max_node_size_cm > 3:
            return 'pN3b'
        if num_positive_nodes == 1 and laterality == 'ipsilateral':
            return 'pN2a'
        return 'pN3b'

    # ENE-negative pathways
    if num_positive_nodes == 1:
        if laterality == 'ipsilateral':
            if max_node_size_cm and max_node_size_cm > 6:
                return 'pN3a'
            elif max_node_size_cm and max_node_size_cm > 3:
                return 'pN2a'
            else:
                return 'pN1'
        else:
            if max_node_size_cm and max_node_size_cm > 6:
                return 'pN3a'
            else:
                return 'pN2c'
    elif laterality in ['bilateral', 'contralateral']:
        if max_node_size_cm and max_node_size_cm > 6:
            return 'pN3a'
        else:
            return 'pN2c'
    else:
        # Multiple ipsilateral nodes, ENE-negative
        if max_node_size_cm and max_node_size_cm > 6:
            return 'pN3a'
        else:
            return 'pN2b'


def determine_stage_group(pt: str, pn: str, m: str) -> str:
    """
    Determine pathological stage group per AJCC 8th edition
    for HPV-mediated (p16+) oropharyngeal cancer.
    """
    if m == 'M1':
        return 'IV'

    pt_num = int(re.search(r'(\d)', pt).group(1)) if re.search(r'(\d)', pt) else 0
    pn_num = int(re.search(r'(\d)', pn).group(1)) if re.search(r'(\d)', pn) else 0

    # Stage I: pT1-2, pN0-1
    if pt_num in [1, 2] and pn_num in [0, 1]:
        return 'I'

    # Stage II: pT1-2 with pN2 OR pT3 with pN0-1
    if pt_num in [1, 2] and pn_num == 2:
        return 'II'
    if pt_num == 3 and pn_num in [0, 1]:
        return 'II'

    # Stage III: remaining combinations
    if pt_num in [1, 2] and pn_num == 3:
        return 'III'
    if pt_num == 3 and pn_num in [2, 3]:
        return 'III'
    if pt_num == 4:
        return 'III'

    return 'Unknown'


def extract_clinical_data(patient_data: dict) -> dict:
    """
    Extract and synthesize relevant clinical and pathological data
    from EHR query results for staging determination.
    """
    extracted = {
        'p16_positive': False,
        'primary_site': None,
        'tumor_size_cm': None,
        'invasion_findings': '',
        'num_positive_nodes': 0,
        'max_node_size_cm': None,
        'node_laterality': None,
        'ene_positive': False,
        'distant_metastasis': False,
        'text_tnm': {}
    }

    all_text = ''

    # Parse diagnoses for p16 status, primary site
    for d in patient_data.get('diagnoses', []):
        if not isinstance(d, dict):
            continue
        name = d.get('diagnosis_name', '') or ''
        all_text += ' ' + name

        if 'p16' in name.lower() or 'hpv' in name.lower():
            extracted['p16_positive'] = True
        if 'tonsil' in name.lower() or 'oropharyn' in name.lower() or 'base of tongue' in name.lower():
            extracted['primary_site'] = 'oropharynx'

    # Parse admission diagnoses and discharge summaries
    for a in patient_data.get('admissions', []):
        if not isinstance(a, dict):
            continue
        for field in ['admission_diagnosis', 'discharge_diagnosis', 'document_content']:
            text = a.get(field, '') or ''
            all_text += ' ' + text

            if 'p16' in text.lower() or 'hpv' in text.lower():
                extracted['p16_positive'] = True

            if 'tonsil' in text.lower() or 'oropharyn' in text.lower() or 'base of tongue' in text.lower():
                extracted['primary_site'] = 'oropharynx'

            # Extract nodal details from discharge diagnosis
            # Look for patterns like "3 of 27" or "3/27" positive
            node_count_match = re.search(r'(\d+)\s+of\s+\d+\s+(?:ipsilateral\s+)?nodes?\s+positive', text, re.IGNORECASE)
            if not node_count_match:
                node_count_match = re.search(r'(\d+)\s*/\s*\d+\s*positive', text)
            if node_count_match:
                extracted['num_positive_nodes'] = int(node_count_match.group(1))

            # Check ENE status
            if 'extranodal' in text.lower() or 'ene' in text.lower() or 'extracapsular' in text.lower():
                if 'negative' in text.lower() or 'without' in text.lower() or 'no ' in text.lower():
                    extracted['ene_positive'] = False
                elif 'positive' in text.lower() or 'present' in text.lower():
                    extracted['ene_positive'] = True

    # Parse examination findings - prioritize pathology reports for accurate data
    for e in patient_data.get('exams', []):
        if not isinstance(e, dict):
            continue
        findings = e.get('exam_findings', '') or ''
        conclusion = e.get('exam_conclusion', '') or ''
        exam_item = e.get('exam_item_name', '') or ''
        combined = findings + ' ' + conclusion
        all_text += ' ' + combined

        combined_lower = combined.lower()
        item_lower = exam_item.lower()

        # Check p16 status from pathology
        if 'p16' in combined_lower or 'hpv' in combined_lower:
            if 'positive' in combined_lower or 'mediated' in combined_lower:
                extracted['p16_positive'] = True

        # Detect oropharyngeal primary from exam text
        if 'oropharyn' in combined_lower or 'tonsil' in combined_lower or 'base of tongue' in combined_lower:
            extracted['primary_site'] = 'oropharynx'

        is_pathology = 'pathology' in e.get('exam_type', '').lower()

        if is_pathology and ('tonsil' in item_lower or 'neck' in item_lower or 'dissection' in item_lower):
            # Extract tumor size from pathology - e.g. "1.8 cm"
            # Look for carcinoma/tumor followed by size
            size_match = re.search(r'(?:carcinoma|SCC|cancer)[^\n]{0,40}?(\d+\.?\d*)\s*cm', combined, re.IGNORECASE)
            if not size_match:
                # Try size before the site descriptor
                size_match = re.search(r'(\d+\.?\d*)\s*cm', combined, re.IGNORECASE)
            if size_match:
                size_val = float(size_match.group(1))
                if size_val <= 10:
                    extracted['tumor_size_cm'] = size_val

            # Extract positive node count from pathology - multiple patterns
            # Pattern: "positive: 1" or "1 positive"
            node_count_match = re.search(r'positive:\s*(\d+)', combined, re.IGNORECASE)
            if not node_count_match:
                node_count_match = re.search(r'(\d+)\s+of\s+\d+\s+(?:ipsilateral\s+)?nodes?\s+positive', combined, re.IGNORECASE)
            if not node_count_match:
                node_count_match = re.search(r'(\d+)\s*/\s*\d+\s*positive', combined)
            # Pattern: "3 metastatic lymph nodes identified" or "3 positive lymph nodes"
            if not node_count_match:
                node_count_match = re.search(r'(\d+)\s+(?:metastatic|positive)\s+(?:lymph\s+)?nodes?\s+identified', combined, re.IGNORECASE)
            if not node_count_match:
                node_count_match = re.search(r'(\d+)\s+(?:metastatic|positive)\s+(?:lymph\s+)?nodes?', combined, re.IGNORECASE)
            if node_count_match:
                extracted['num_positive_nodes'] = int(node_count_match.group(1))

            # Extract max node/metastasis size from pathology
            # Pattern: "largest metastatic focus 2.5 cm" or "largest metastasis <= 6 cm" or "largest node 3.4 cm"
            max_node_match = re.search(r'largest[^\n]{0,30}?(\d+\.?\d*)\s*cm', combined, re.IGNORECASE)
            if max_node_match:
                extracted['max_node_size_cm'] = float(max_node_match.group(1))

            # Check ENE status from pathology
            if 'extranodal' in combined_lower or 'ene' in combined_lower or 'extracapsular' in combined_lower:
                if 'no ' in combined_lower or 'negative' in combined_lower or 'without' in combined_lower:
                    extracted['ene_positive'] = False
                elif 'positive' in combined_lower or 'present' in combined_lower:
                    extracted['ene_positive'] = True

            # Check for ipsilateral vs bilateral from pathology report specifically
            # Only check within nodal context to avoid matching 'bilaterally mobile vocal cords' etc.
            node_context_patterns = [
                r'(?:node|nodal|lymph|metasta|neck\s+dissection|level\s+[iv]+)[^\n]{0,80}',
                r'[^\n]{0,80}(?:node|nodal|lymph|metasta)'
            ]
            node_context_text = ''
            for pattern in node_context_patterns:
                for m in re.finditer(pattern, combined_lower):
                    node_context_text += ' ' + m.group(0)

            if 'ipsilateral' in node_context_text and 'bilateral' not in node_context_text and 'contralateral' not in node_context_text:
                extracted['node_laterality'] = 'ipsilateral'
            elif 'bilateral' in node_context_text:
                extracted['node_laterality'] = 'bilateral'
            elif 'contralateral' in node_context_text:
                extracted['node_laterality'] = 'contralateral'
            # If no explicit laterality in pathology but it's a unilateral dissection
            elif extracted['node_laterality'] is None:
                if re.search(r'(right|left)\s+(?:selective\s+)?(?:neck\s+dissection|levels)', combined_lower):
                    extracted['node_laterality'] = 'ipsilateral'

        # For non-pathology reports (imaging), extract node size (only if not already set from pathology)
        if not is_pathology:
            if extracted['max_node_size_cm'] is None:
                node_match = re.search(r'(?:node|nodes|nodal)[^\n]{0,30}?(\d+\.?\d*)\s*cm', combined_lower)
                if node_match:
                    extracted['max_node_size_cm'] = float(node_match.group(1))

            if 'distant metast' in combined_lower or 'metastatic disease' in combined_lower:
                if 'no evidence' not in combined_lower and 'no distant' not in combined_lower and 'without' not in combined_lower:
                    extracted['distant_metastasis'] = True

    # Parse anesthesia records
    for a in patient_data.get('anesthesia', []):
        if not isinstance(a, dict):
            continue
        for field in ['preoperative_diagnosis', 'propose_surgery_name', 'intraoperative_surgical_name']:
            text = a.get(field, '') or ''
            all_text += ' ' + text

    # Determine node laterality from context (only if not already set from pathology)
    all_text_lower = all_text.lower()
    if extracted['node_laterality'] is None:
        # Only check nodal context to avoid matching unrelated 'bilateral' mentions
        node_context_patterns = [
            r'(?:node|nodal|lymph|metasta|neck\s+dissection|level\s+[iv]+)[^\n]{0,80}',
            r'[^\n]{0,80}(?:node|nodal|lymph|metasta)'
        ]
        node_context_text = ''
        for pattern in node_context_patterns:
            for m in re.finditer(pattern, all_text_lower):
                node_context_text += ' ' + m.group(0)

        if 'bilateral' in node_context_text:
            extracted['node_laterality'] = 'bilateral'
        elif 'contralateral' in node_context_text:
            extracted['node_laterality'] = 'contralateral'
        else:
            extracted['node_laterality'] = 'ipsilateral'

    # Check for ENE from all text if not already determined
    if 'extranodal' in all_text_lower or 'ene' in all_text_lower or 'extracapsular' in all_text_lower:
        if 'negative' in all_text_lower or 'without' in all_text_lower or 'no ' in all_text_lower:
            extracted['ene_positive'] = False
        elif 'positive' in all_text_lower or 'present' in all_text_lower:
            extracted['ene_positive'] = True

    # Store raw text TNM for reference only
    text_tnm = {}
    pt_match = re.search(r'\bpT([1-4](?:a|b|is)?)\b', all_text)
    if pt_match:
        text_tnm['pT'] = f"pT{pt_match.group(1)}"
    pn_match = re.search(r'\bpN([0-3](?:a|b|c)?)\b', all_text)
    if pn_match:
        text_tnm['pN'] = f"pN{pn_match.group(1)}"
    m_match = re.search(r'\bM([0-1])\b', all_text)
    if m_match:
        text_tnm['M'] = f"M{m_match.group(1)}"
    extracted['text_tnm'] = text_tnm

    return extracted


async def main_async(patient_id: str):
    """Main async function to compute pathological staging."""
    patient_data = await query_patient_data(patient_id)

    print(f"=" * 70)
    print(f"HPV-Mediated (p16+) Oropharyngeal Cancer - Pathological Staging")
    print(f"AJCC 8th Edition (2017)")
    print(f"=" * 70)
    print(f"Patient ID: {patient_id}")
    print()

    # Step 2: Extract clinical data
    clinical = extract_clinical_data(patient_data)

    print(f"--- Extracted Clinical Data ---")
    print(f"  p16 Positive: {clinical.get('p16_positive')}")
    print(f"  Primary Site: {clinical.get('primary_site')}")
    print(f"  Tumor Size (cm): {clinical.get('tumor_size_cm')}")
    print(f"  Invasion Findings: {clinical.get('invasion_findings', '')}")
    print(f"  # Positive Nodes: {clinical.get('num_positive_nodes')}")
    print(f"  Max Node Size (cm): {clinical.get('max_node_size_cm')}")
    print(f"  Node Laterality: {clinical.get('node_laterality')}")
    print(f"  ENE Positive: {clinical.get('ene_positive')}")
    print(f"  Distant Metastasis: {clinical.get('distant_metastasis')}")
    print(f"  EHR Text TNM (for ref): {clinical.get('text_tnm')}")
    print()

    # Step 3: Compute pT, pN, M from actual pathology data
    # This is the authoritative calculation, not the EHR text TNM
    pt = determine_pt_category(
        tumor_size_cm=clinical.get('tumor_size_cm'),
        invasion_findings=clinical.get('invasion_findings', '')
    )
    pn = determine_pn_category(
        num_positive_nodes=clinical.get('num_positive_nodes', 0),
        laterality=clinical.get('node_laterality', 'ipsilateral'),
        max_node_size_cm=clinical.get('max_node_size_cm'),
        ene_positive=clinical.get('ene_positive', False)
    )
    m = 'M1' if clinical.get('distant_metastasis', False) else 'M0'

    # Step 4: Determine stage group
    stage = determine_stage_group(pt, pn, m)

    # Print relevant diagnoses
    print(f"--- Relevant Diagnoses ---")
    for d in clinical.get('text_tnm', {}).items():
        print(f"  EHR recorded: {d}")
    print()

    print(f"--- Computed Pathological Staging (AJCC 8th) ---")
    print(f"  pT: {pt}")
    print(f"  pN: {pn}")
    print(f"  M:  {m}")
    print(f"  Pathological Stage Group: {stage}")
    print()

    interpretations = {
        'I': 'Early stage; favorable prognosis; potential candidate for treatment de-intensification protocols. >85% 3-year overall survival.',
        'II': 'Intermediate stage; favorable but higher risk than Stage I; standard combined modality therapy typically recommended.',
        'III': 'Locally advanced; higher risk; full-dose combined modality therapy warranted.',
        'IV': 'Distant metastatic disease; systemic therapy focus.'
    }
    interp = interpretations.get(stage, 'Unable to determine interpretation')

    print(f"  Interpretation: {interp}")
    print()

    result = {
        'calculator': 'HPV-Mediated (p16+) Oropharyngeal Cancer (Pathological)',
        'patient_id': patient_id,
        'staging_system': 'AJCC 8th Edition (2017) - Pathological',
        'p16_status': 'Positive' if clinical.get('p16_positive') else 'Not confirmed',
        'pT': pt,
        'pN': pn,
        'M': m,
        'stage_group': stage,
        'interpretation': interp
    }

    print(f"--- Structured Output ---")
    print(json.dumps(result, indent=2))

    return result


def main():
    parser = argparse.ArgumentParser(
        description='HPV-Mediated (p16+) Oropharyngeal Cancer Pathological Staging Calculator (AJCC 8th Edition)'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID for EHR data retrieval'
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
