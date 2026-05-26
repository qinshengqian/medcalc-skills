#!/usr/bin/env python3
"""
Colorectal Cancer TNM Staging Calculator - AJCC 8th Edition (2017)

Determines pathologic TNM stage for colorectal adenocarcinoma based on:
- Depth of tumor invasion (T category)
- Number of positive regional lymph nodes (N category)
- Presence of distant metastasis (M category)
- MMR protein status
- CEA level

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


def parse_sql_result(result) -> list:
    """Parse SQL result from MCPManager into a list of row dicts."""
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Result format: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    return parsed if isinstance(parsed, list) else []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all relevant clinical data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # 1. Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time
            """
        }
    )
    data["diagnoses"] = parse_sql_result(diag_result)

    # 2. Get pathology/examination reports (focus on colon/sigmoid)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, exam_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (exam_item_name ILIKE '%pathol%' OR exam_item_name ILIKE '%colon%'
                 OR exam_item_name ILIKE '%sigmoid%' OR exam_item_name ILIKE '%colectom%'
                 OR exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%MRI%'
                 OR exam_item_name ILIKE '%PET%' OR exam_item_name ILIKE '%ultrasound%'
                 OR exam_item_name ILIKE '%endosc%' OR exam_item_name ILIKE '%FNA%')
            ORDER BY exam_time DESC
            """
        }
    )
    data["examinations"] = parse_sql_result(exam_result)

    # 3. Get laboratory results (CEA, liver function)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%CEA%' OR test_item_name ILIKE '%carcinoembryonic%'
                 OR test_item_name ILIKE '%ALT%' OR test_item_name ILIKE '%AST%'
                 OR test_item_name ILIKE '%bilirubin%' OR test_item_name ILIKE '%alkaline%'
                 OR test_item_name ILIKE '%ALP%' OR test_item_name ILIKE '%albumin%')
            ORDER BY report_time DESC
            """
        }
    )
    data["labs"] = parse_sql_result(lab_result)

    await manager.cleanup()
    return data


def determine_t_category(findings: str, conclusion: str) -> tuple:
    """
    Determine pathologic T category based on pathology findings.
    
    Returns (t_category, t_description)
    """
    text = (findings + " " + conclusion).lower()

    # Check in order from most advanced to least
    if any(phrase in text for phrase in ["directly invades", "adheres to other organ", "t4b"]):
        return ("pT4b", "Tumor directly invades or adheres to other organs/structures")
    if any(phrase in text for phrase in ["visceral peritoneum", "penetrates the visceral", "t4a", "serosal"]):
        return ("pT4a", "Tumor penetrates the visceral peritoneum")
    if any(phrase in text for phrase in [
        "through the muscularis propria", "into the pericol", "into pericol",
        "into the pericolorectal", "into the pericolic", "through muscularis",
        "extends through muscularis", "beyond the muscularis",
        "into the subserosa", "t3"
    ]):
        return ("pT3", "Tumor extends through muscularis propria into pericolorectal/pericolic tissue")
    if any(phrase in text for phrase in ["into the muscularis propria", "muscularis propria", "t2"]):
        # Make sure it's not "through" muscularis propria (which is T3)
        if "through the muscularis" not in text and "through muscularis" not in text and "extends through" not in text:
            return ("pT2", "Tumor invades the muscularis propria")
    if any(phrase in text for phrase in ["submucosa", "t1"]):
        return ("pT1", "Tumor invades the submucosa")
    if any(phrase in text for phrase in ["tis", "in situ"]):
        return ("pTis", "Carcinoma in situ")
    
    return ("pTX", "Primary tumor cannot be assessed")


def determine_n_category(findings: str, conclusion: str) -> tuple:
    """
    Determine pathologic N category based on lymph node findings.
    
    Returns (n_category, n_description, positive_nodes, total_nodes)
    """
    text = findings + " " + conclusion
    text_lower = text.lower()

    # Look for patterns like "2/18 positive" or "2 of 18" or "2 out of 18"
    positive = None
    total = None

    # Pattern: X/Y positive
    match = re.search(r'(\d+)\s*/\s*(\d+)\s*positive', text)
    if match:
        positive = int(match.group(1))
        total = int(match.group(2))
    
    # Pattern: X of Y or X out of Y  
    if positive is None:
        match = re.search(r'(\d+)\s+(?:of|out\s+of)\s+(\d+)', text)
        if match:
            positive = int(match.group(1))
            total = int(match.group(2))

    # Pattern: X positive lymph node
    if positive is None:
        match = re.search(r'(\d+)\s+positive\s+(?:for\s+)?(?:metastas|lymph)', text_lower)
        if match:
            positive = int(match.group(1))

    # Pattern: no positive / negative
    if positive is None:
        if any(phrase in text_lower for phrase in ["no positive", "negative for metastas", "no regional lymph", "n0"]):
            positive = 0

    # Check for tumor deposits without positive nodes
    if positive is None:
        match = re.search(r'(\d+)\s*tumor\s*deposit', text_lower)
        if match:
            n_deposits = int(match.group(1))
            if n_deposits > 0 and positive in [None, 0]:
                return ("pN1c", "Tumor deposit(s) without positive lymph nodes", n_deposits, total)

    if positive is None:
        return ("pNX", "Regional lymph nodes cannot be assessed", None, total)

    # Classify N category based on number of positive nodes
    if positive == 0:
        return ("pN0", "No regional lymph node metastasis", 0, total)
    elif positive == 1:
        return ("pN1a", "1 positive regional lymph node", 1, total)
    elif positive >= 2 and positive <= 3:
        return ("pN1b", "2-3 positive regional lymph nodes", positive, total)
    elif positive >= 4 and positive <= 6:
        return ("pN2a", "4-6 positive regional lymph nodes", positive, total)
    elif positive >= 7:
        return ("pN2b", "7 or more positive regional lymph nodes", positive, total)
    
    return ("pNX", "Regional lymph nodes cannot be assessed", positive, total)


def determine_m_category(diagnoses: list, examinations: list) -> tuple:
    """
    Determine M category (distant metastasis) for colorectal cancer.
    
    Critical: Must distinguish between:
    - True colorectal metastases (M1) to distant organs
    - Separate synchronous primary tumors (M0)
    
    Returns (m_category, m_description, m_reasoning)
    """
    # Collect all findings about distant sites
    distant_sites = []
    colon_met_sites = []
    
    for exam in examinations:
        item_name = exam.get("exam_item_name", "").lower()
        findings = exam.get("exam_findings", "").lower()
        conclusion = exam.get("exam_conclusion", "").lower()
        text = findings + " " + conclusion

        # Check liver findings
        if "liver" in item_name or "liver" in findings:
            # HCC features: arterial hyperenhancement, washout, capsule - NOT colon mets
            if any(phrase in text for phrase in ["hepatocellular carcinoma", "hcc", "arterial phase hyperenhancement", "washout"]):
                distant_sites.append({"organ": "liver", "type": "separate_primary", "detail": "Hepatocellular carcinoma (separate primary)"})
            elif any(phrase in text for phrase in ["metastatic", "metastasis", "colorectal metastasis"]):
                colon_met_sites.append("liver")
                distant_sites.append({"organ": "liver", "type": "colorectal_metastasis", "detail": "Liver metastasis from colorectal cancer"})
            else:
                distant_sites.append({"organ": "liver", "type": "indeterminate", "detail": "Liver lesion - nature uncertain"})

        # Check lung findings  
        if "lung" in item_name or "chest" in item_name or "lobe" in item_name:
            # Primary lung cancer: TTF-1+, Napsin A+, CK7+, CK20-, CDX2- → NOT colon mets
            if any(phrase in text for phrase in ["primary lung", "ttf-1", "napsin a", "adenocarcinoma"]):
                # Check for colon metastasis markers
                if "ck20" in text or "cdx2" in text:
                    if "ck20 positive" in text or "cdx2 positive" in text:
                        colon_met_sites.append("lung")
                        distant_sites.append({"organ": "lung", "type": "colorectal_metastasis", "detail": "Lung metastasis from colorectal cancer"})
                    else:
                        distant_sites.append({"organ": "lung", "type": "separate_primary", "detail": "Primary lung adenocarcinoma (TTF-1+, CK20-, CDX2-)"})
                else:
                    distant_sites.append({"organ": "lung", "type": "separate_primary", "detail": "Primary lung adenocarcinoma (separate primary)"})
            elif any(phrase in text for phrase in ["metastatic", "metastasis from", "colorectal metastasis"]):
                colon_met_sites.append("lung")
                distant_sites.append({"organ": "lung", "type": "colorectal_metastasis", "detail": "Lung metastasis from colorectal cancer"})

        # Check peritoneal findings
        if any(phrase in text for phrase in ["peritoneal metastasis", "peritoneal carcinomatosis", "peritoneal implant"]):
            colon_met_sites.append("peritoneum")
            distant_sites.append({"organ": "peritoneum", "type": "colorectal_metastasis", "detail": "Peritoneal metastasis"})

    # Also check diagnoses for M1 indicators
    for diag in diagnoses:
        diag_name = diag.get("diagnosis_name", "").lower()
        if "metastatic" in diag_name and "colon" in diag_name:
            if "liver" in diag_name:
                colon_met_sites.append("liver")
            if "lung" in diag_name:
                colon_met_sites.append("lung")
            if "peritoneum" in diag_name or "peritoneal" in diag_name:
                colon_met_sites.append("peritoneum")

    # Remove duplicates
    colon_met_sites = list(set(colon_met_sites))

    # Determine M category
    if len(colon_met_sites) == 0:
        reasoning = "No evidence of distant metastasis from colorectal cancer."
        if distant_sites:
            for site in distant_sites:
                if site["type"] == "separate_primary":
                    reasoning += f" {site['organ'].capitalize()}: {site['detail']}."
                elif site["type"] == "indeterminate":
                    reasoning += f" {site['organ'].capitalize()}: {site['detail']}."
        return ("M0", "No distant metastasis", reasoning)

    elif len(colon_met_sites) == 1 and "peritoneum" not in colon_met_sites:
        return ("M1a", f"Metastasis confined to one organ ({colon_met_sites[0]}) without peritoneal metastasis",
                f"Colorectal cancer metastasis to {colon_met_sites[0]} identified.")

    elif "peritoneum" in colon_met_sites or len(colon_met_sites) > 1:
        sites_str = ", ".join(colon_met_sites)
        return ("M1b", "Metastasis in more than one organ and/or peritoneal metastasis",
                f"Colorectal cancer metastasis to: {sites_str}.")

    return ("M0", "No distant metastasis", "Insufficient data to determine distant metastasis.")


def determine_mmr_status(findings: str, conclusion: str) -> str:
    """Determine MMR protein status from pathology findings."""
    text = (findings + " " + conclusion).lower()
    if any(phrase in text for phrase in ["intact", "mmr intact", "pmms", "mss", "microsatellite stable", "proficient"]):
        return "Intact (pMMR/MSS)"
    elif any(phrase in text for phrase in ["deficient", "loss", "dmmr", "msi-h", "msi high"]):
        return "Deficient (dMMR/MSI-H)"
    return "Not assessed"


def get_cea_level(labs: list) -> tuple:
    """Extract CEA level from lab results. Returns (value, unit, is_elevated)."""
    for lab in labs:
        test_name = lab.get("test_item_name", "").upper()
        if "CEA" in test_name or "CARCINOEMBRYONIC" in test_name:
            try:
                value = float(lab.get("test_result", 0))
                unit = lab.get("unit", "ng/mL")
                normal_high = lab.get("normal_high", 3.0)
                is_elevated = value > normal_high
                return (value, unit, is_elevated)
            except (ValueError, TypeError):
                pass
    return (None, "ng/mL", None)


def determine_stage_group(t_cat: str, n_cat: str, m_cat: str) -> tuple:
    """
    Determine AJCC 8th Edition prognostic stage group.
    
    Returns (stage_group, stage_description)
    """
    # Extract numeric T value
    t_val = 0
    if "T1" in t_cat and "T10" not in t_cat and "T11" not in t_cat and "T12" not in t_cat:
        t_val = 1
    elif "T2" in t_cat:
        t_val = 2
    elif "T3" in t_cat:
        t_val = 3
    elif "T4a" in t_cat:
        t_val = 4
    elif "T4b" in t_cat:
        t_val = 5  # Differentiate T4a from T4b
    elif "Tis" in t_cat:
        t_val = 0

    # Extract numeric N value
    n_val = 0
    if "N0" in n_cat:
        n_val = 0
    elif "N1a" in n_cat:
        n_val = 1
    elif "N1b" in n_cat:
        n_val = 2
    elif "N1c" in n_cat:
        n_val = 3
    elif "N2a" in n_cat:
        n_val = 4
    elif "N2b" in n_cat:
        n_val = 5

    # M category
    if m_cat == "M1a":
        return ("IVA", "Any T, Any N, M1a")
    elif m_cat == "M1b":
        return ("IVB", "Any T, Any N, M1b")

    # M0 staging
    if n_val == 0:  # N0
        if t_val == 1 or t_val == 2:
            return ("I", "T1-T2, N0, M0")
        elif t_val == 3:
            return ("IIA", "T3, N0, M0")
        elif t_val == 4:  # T4a
            return ("IIB", "T4a, N0, M0")
        elif t_val == 5:  # T4b
            return ("IIC", "T4b, N0, M0")
    elif n_val in [1, 2, 3]:  # N1 (N1a, N1b, N1c)
        if t_val == 1 or t_val == 2:
            return ("IIIA", "T1-T2, N1, M0")
        elif t_val == 3 or t_val == 4:  # T3 or T4a
            return ("IIIB", "T3-T4a, N1, M0")
        elif t_val == 5:  # T4b
            return ("IIIC", "T4b, N1, M0")
    elif n_val == 4:  # N2a
        if t_val == 1:
            return ("IIIA", "T1, N2a, M0")
        elif t_val == 2 or t_val == 3:
            return ("IIIB", "T2-T3, N2a, M0")
        elif t_val == 4:  # T4a
            return ("IIIC", "T4a, N2a, M0")
        elif t_val == 5:  # T4b
            return ("IIIC", "T4b, N2a, M0")
    elif n_val == 5:  # N2b
        if t_val == 1 or t_val == 2:
            return ("IIIB", "T1-T2, N2b, M0")
        elif t_val == 3 or t_val == 4:
            return ("IIIC", "T3-T4a, N2b, M0")
        elif t_val == 5:
            return ("IIIC", "T4b, N2b, M0")

    return ("Unknown", "Unable to determine stage group")


async def calculate_colorectal_tnm(patient_id: str) -> dict:
    """Main function to calculate colorectal cancer TNM stage."""
    
    # Step 1: Get patient data
    data = await get_patient_data(patient_id)
    
    # Step 2: Find the colorectal pathology report
    colon_path_findings = ""
    colon_path_conclusion = ""
    
    for exam in data["examinations"]:
        item_name = exam.get("exam_item_name", "").lower()
        if any(phrase in item_name for phrase in ["colectom", "colon", "sigmoid"]) and "pathol" in item_name:
            colon_path_findings = exam.get("exam_findings", "")
            colon_path_conclusion = exam.get("exam_conclusion", "")
            break
    
    # If no specific colon pathology found, look for any surgical pathology with colon/adenocarcinoma
    if not colon_path_findings:
        for exam in data["examinations"]:
            if exam.get("exam_type", "").lower() == "pathology":
                findings = exam.get("exam_findings", "").lower()
                conclusion = exam.get("exam_conclusion", "").lower()
                if any(phrase in findings + " " + conclusion for phrase in ["colon", "sigmoid", "colorectal", "adenocarcinoma"]):
                    colon_path_findings = exam.get("exam_findings", "")
                    colon_path_conclusion = exam.get("exam_conclusion", "")
                    break

    # Step 3: Determine T category
    t_category, t_description = determine_t_category(colon_path_findings, colon_path_conclusion)

    # Step 4: Determine N category
    n_category, n_description, positive_nodes, total_nodes = determine_n_category(colon_path_findings, colon_path_conclusion)

    # Step 5: Determine M category
    m_category, m_description, m_reasoning = determine_m_category(data["diagnoses"], data["examinations"])

    # Step 6: Determine stage group
    stage_group, stage_description = determine_stage_group(t_category, n_category, m_category)

    # Step 7: Get MMR status
    mmr_status = determine_mmr_status(colon_path_findings, colon_path_conclusion)

    # Step 8: Get CEA level
    cea_value, cea_unit, cea_elevated = get_cea_level(data["labs"])

    # Build result
    result = {
        "patient_id": patient_id,
        "t_category": t_category,
        "t_description": t_description,
        "n_category": n_category,
        "n_description": n_description,
        "positive_lymph_nodes": positive_nodes,
        "total_lymph_nodes": total_nodes,
        "m_category": m_category,
        "m_description": m_description,
        "m_reasoning": m_reasoning,
        "stage_group": stage_group,
        "stage_description": stage_description,
        "mmr_status": mmr_status,
        "cea_level": cea_value,
        "cea_unit": cea_unit,
        "cea_elevated": cea_elevated,
        "pathology_findings": colon_path_findings,
        "pathology_conclusion": colon_path_conclusion
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Colorectal Cancer TNM Staging - AJCC 2017")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    result = asyncio.run(calculate_colorectal_tnm(args.patient_id))

    # Print formatted output
    print("=" * 60)
    print("COLORECTAL CANCER TNM STAGING - AJCC 8th Edition (2017)")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print("-" * 60)
    print(f"\nT Category: {result['t_category']}")
    print(f"  Description: {result['t_description']}")
    print(f"\nN Category: {result['n_category']}")
    print(f"  Description: {result['n_description']}")
    if result['positive_lymph_nodes'] is not None:
        print(f"  Positive Nodes: {result['positive_lymph_nodes']}/{result['total_lymph_nodes']}")
    print(f"\nM Category: {result['m_category']}")
    print(f"  Description: {result['m_description']}")
    print(f"  Reasoning: {result['m_reasoning']}")
    print("-" * 60)
    print(f"\nAJCC Stage Group: {result['stage_group']}")
    print(f"  Description: {result['stage_description']}")
    print("-" * 60)
    print(f"\nMMR Status: {result['mmr_status']}")
    if result['cea_level'] is not None:
        cea_status = "Elevated" if result['cea_elevated'] else "Normal"
        print(f"CEA Level: {result['cea_level']} {result['cea_unit']} ({cea_status})")
    print("-" * 60)
    print(f"\nPathology Findings: {result['pathology_findings']}")
    print(f"Pathology Conclusion: {result['pathology_conclusion']}")
    print("=" * 60)

    # Also output JSON for programmatic use
    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
