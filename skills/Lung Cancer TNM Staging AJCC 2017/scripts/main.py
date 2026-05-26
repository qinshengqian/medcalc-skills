#!/usr/bin/env python3
"""
Lung Cancer TNM Staging Calculator - AJCC 8th Edition (2017)

Determines TNM stage for lung cancer based on:
- Tumor size and local invasion (T category)
- Regional lymph node involvement (N category)
- Distant metastasis (M category)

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
            SELECT diagnosis_name, diagnosis_class_name, diagnosis_code,
                   main_flag, diagnosis_source, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time
            """
        }
    )
    data["diagnoses"] = parse_sql_result(diag_result)

    # 2. Get examination reports relevant to lung cancer staging
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                   exam_time, exam_abnormal_flag
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (exam_item_name ILIKE '%chest%' OR exam_item_name ILIKE '%thorax%'
                 OR exam_item_name ILIKE '%lung%' OR exam_item_name ILIKE '%pulmonary%'
                 OR exam_item_name ILIKE '%PET%' OR exam_item_name ILIKE '%biopsy%'
                 OR exam_item_name ILIKE '%bronch%' OR exam_item_name ILIKE '%EBUS%'
                 OR exam_item_name ILIKE '%TBNA%' OR exam_item_name ILIKE '%FNA%'
                 OR exam_item_name ILIKE '%pathol%' OR exam_item_name ILIKE '%cytology%'
                 OR exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%MRI%'
                 OR exam_item_name ILIKE '%nodule%')
            ORDER BY exam_time DESC
            """
        }
    )
    data["examinations"] = parse_sql_result(exam_result)

    # 3. Get laboratory results (tumor markers, etc.)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%CEA%' OR test_item_name ILIKE '%carcinoembryonic%'
                 OR test_item_name ILIKE '%AFP%' OR test_item_name ILIKE '%alpha-fetoprotein%'
                 OR test_item_name ILIKE '%NSE%' OR test_item_name ILIKE '%CYFRA%'
                 OR test_item_name ILIKE '%SCC%' OR test_item_name ILIKE '%proGRP%')
            ORDER BY report_time DESC
            """
        }
    )
    data["labs"] = parse_sql_result(lab_result)

    await manager.cleanup()
    return data


def extract_tumor_size(text: str) -> float:
    """
    Extract tumor size in cm from clinical text.
    Looks for patterns like '1.6 cm', '16 mm', '1.6 x 1.2 cm', etc.
    Returns the largest dimension found in cm.
    """
    sizes_cm = []

    # Pattern: X.X cm or X cm
    matches = re.findall(r'(\d+\.?\d*)\s*cm', text)
    for m in matches:
        try:
            sizes_cm.append(float(m))
        except ValueError:
            pass

    # Pattern: X.X mm (convert to cm)
    matches = re.findall(r'(\d+\.?\d*)\s*mm', text)
    for m in matches:
        try:
            val = float(m)
            if val > 5:  # Likely mm if > 5 (filter out small mm measurements)
                sizes_cm.append(val / 10.0)
        except ValueError:
            pass

    # Pattern: X.X x Y.Y cm (take first dimension)
    matches = re.findall(r'(\d+\.?\d*)\s*x\s*(\d+\.?\d*)\s*cm', text)
    for m in matches:
        try:
            sizes_cm.append(float(m[0]))
            sizes_cm.append(float(m[1]))
        except ValueError:
            pass

    if sizes_cm:
        return max(sizes_cm)
    return None


def determine_t_category(findings: str, conclusion: str, tumor_size: float = None) -> tuple:
    """
    Determine T category based on tumor size and invasion features.

    Returns (t_category, t_description, size_cm)
    """
    text = (findings + " " + conclusion).lower()

    # Check for T4 features first (most advanced)
    t4_keywords = [
        "diaphragm invasion", "invades diaphragm", "mediastinal invasion",
        "invades mediastinum", "invades heart", "cardiac invasion",
        "great vessel invasion", "invades great vessel", "tracheal invasion",
        "invades trachea", "esophageal invasion", "invades esophagus",
        "vertebral body invasion", "invades vertebral", "carinal invasion",
        "invades carina", "different ipsilateral lobe", "separate tumor nodule in different",
        "t4"
    ]
    if any(kw in text for kw in t4_keywords):
        return ("T4", "Tumor >7 cm or invading diaphragm, mediastinum, heart, great vessels, trachea, esophagus, vertebral body, carina; or separate tumor nodule(s) in different ipsilateral lobe", tumor_size)

    # Check for T3 features
    t3_keywords = [
        "chest wall invasion", "invades chest wall", "phrenic nerve",
        "parietal pleura", "invades parietal", "same lobe",
        "separate tumor nodule in same lobe", "t3"
    ]
    t3_size = tumor_size is not None and tumor_size > 5.0 and tumor_size <= 7.0
    if any(kw in text for kw in t3_keywords) or t3_size:
        if t3_size and not any(kw in text for kw in t3_keywords):
            return ("T3", f"Tumor >5 cm but ≤7 cm", tumor_size)
        return ("T3", "Tumor >5 cm but ≤7 cm OR invading chest wall, phrenic nerve, parietal pleura; or separate tumor nodule(s) in same lobe", tumor_size)

    # Size-based T classification (T1a, T1b, T1c, T2a, T2b)
    if tumor_size is not None:
        if tumor_size <= 1.0:
            return ("T1a", "Tumor ≤1 cm", tumor_size)
        elif tumor_size <= 2.0:
            return ("T1b", "Tumor >1 cm but ≤2 cm", tumor_size)
        elif tumor_size <= 3.0:
            return ("T1c", "Tumor >2 cm but ≤3 cm", tumor_size)
        elif tumor_size <= 4.0:
            return ("T2a", "Tumor >3 cm but ≤4 cm", tumor_size)
        elif tumor_size <= 5.0:
            return ("T2b", "Tumor >4 cm but ≤5 cm", tumor_size)
        elif tumor_size <= 7.0:
            return ("T3", "Tumor >5 cm but ≤7 cm", tumor_size)
        else:
            return ("T4", "Tumor >7 cm", tumor_size)

    # Check for T2 features without specific size
    t2_keywords = [
        "main bronchus", "visceral pleura", "atelectasis",
        "pneumonitis", "t2a", "t2b"
    ]
    if any(kw in text for kw in t2_keywords):
        if "t2b" in text:
            return ("T2b", "Tumor >4 cm but ≤5 cm or T2 features", tumor_size)
        return ("T2a", "Tumor >3 cm but ≤4 cm or T2 features", tumor_size)

    # Check for explicit T1 subcategories in text
    if "t1a" in text:
        return ("T1a", "Tumor ≤1 cm", tumor_size)
    elif "t1b" in text:
        return ("T1b", "Tumor >1 cm but ≤2 cm", tumor_size)
    elif "t1c" in text:
        return ("T1c", "Tumor >2 cm but ≤3 cm", tumor_size)

    return ("TX", "Primary tumor cannot be assessed", tumor_size)


def determine_n_category(examinations: list, diagnoses: list) -> tuple:
    """
    Determine N category based on lymph node evaluation.

    Checks EBUS-TBNA, mediastinoscopy, surgical pathology for node status.

    Returns (n_category, n_description, n_reasoning)
    """
    # Collect all node-related information
    node_findings = []
    positive_stations = []
    negative_stations = []
    has_ebus = False
    has_mediastinoscopy = False

    for exam in examinations:
        item_name = exam.get("exam_item_name", "").lower()
        findings = exam.get("exam_findings", "").lower()
        conclusion = exam.get("exam_conclusion", "").lower()
        text = findings + " " + conclusion

        # Check EBUS-TBNA results
        if "ebus" in item_name or "tbna" in item_name:
            has_ebus = True
            if "no malignant" in text or "negative" in text or "benign" in text:
                # Extract station numbers
                stations = re.findall(r'station\s*(\d+[a-z]?)', text)
                if not stations:
                    stations = re.findall(r'(\d+[a-z]?)\s*station', text)
                for s in stations:
                    negative_stations.append(s)
                node_findings.append(f"EBUS-TBNA: Negative for malignancy ({', '.join(stations) if stations else 'sampled stations'})")
            elif "malignant" in text or "positive" in text or "metastatic" in text:
                stations = re.findall(r'station\s*(\d+[a-z]?)', text)
                if not stations:
                    stations = re.findall(r'(\d+[a-z]?)\s*station', text)
                for s in stations:
                    positive_stations.append(s)
                node_findings.append(f"EBUS-TBNA: Positive for malignancy ({', '.join(stations) if stations else 'sampled stations'})")

        # Check for mediastinoscopy
        if "mediastinoscopy" in item_name or "mediastinoscopy" in text:
            has_mediastinoscopy = True
            if "no malignant" in text or "negative" in text or "benign" in text:
                node_findings.append("Mediastinoscopy: Negative for malignancy")
            elif "malignant" in text or "positive" in text:
                node_findings.append("Mediastinoscopy: Positive for malignancy")

        # Check CT for lymphadenopathy
        if "ct" in item_name and "chest" in item_name:
            if "lymphadenopathy" in text or "adenopathy" in text or "enlarged lymph" in text:
                if "no mediastinal" in text or "no hilar" in text or "without" in text:
                    node_findings.append("CT Chest: No mediastinal or hilar lymphadenopathy")
                else:
                    node_findings.append("CT Chest: Lymphadenopathy noted")
            elif "no mediastinal" in text or "no hilar" in text:
                node_findings.append("CT Chest: No mediastinal or hilar lymphadenopathy")

        # Check surgical pathology for nodes
        if "pathol" in item_name or exam.get("exam_type", "").lower() == "pathology":
            if "lymph node" in text:
                # Look for positive node counts
                match = re.search(r'(\d+)\s*/\s*(\d+)\s*(?:lymph|node)', text)
                if match:
                    pos = int(match.group(1))
                    total = int(match.group(2))
                    node_findings.append(f"Surgical pathology: {pos}/{total} lymph nodes positive")
                    if pos > 0:
                        positive_stations.append("surgical")

    # Also check diagnoses for N category information
    # Only check lung cancer diagnoses (C34) to avoid false matches from other cancer N categories
    for diag in diagnoses:
        diag_name = diag.get("diagnosis_name", "")
        diag_code = diag.get("diagnosis_code", "")
        diag_name_lower = diag_name.lower()
        # Only consider lung cancer diagnoses (ICD code C34.x or containing 'lung')
        is_lung_cancer = (diag_code and diag_code.startswith("C34")) or "lung" in diag_name_lower
        if not is_lung_cancer:
            continue
        # Use word-boundary matching to avoid false matches (e.g., 'adenocarcinoma' should not match 'n1')
        if re.search(r'\bn0\b', diag_name_lower):
            return ("N0", "No regional lymph node metastasis", ";".join(node_findings))
        elif re.search(r'\bn3\b', diag_name_lower):
            return ("N3", "Contralateral mediastinal, contralateral hilar, or supraclavicular lymph node metastasis", ";".join(node_findings))
        elif re.search(r'\bn2\b', diag_name_lower):
            return ("N2", "Ipsilateral mediastinal and/or subcarinal lymph node metastasis", ";".join(node_findings))
        elif re.search(r'\bn1\b', diag_name_lower):
            return ("N1", "Ipsilateral peribronchial, hilar, and/or intrapulmonary lymph node metastasis", ";".join(node_findings))

    # Determine N category from findings
    if positive_stations:
        # Need to determine which stations are positive for N1 vs N2 vs N3
        # N1 stations: 10-14 (hilar, peribronchial, intrapulmonary)
        # N2 stations: 1-9 (mediastinal, subcarinal)
        # N3: contralateral or supraclavicular
        n1_stations = ["10", "10r", "10l", "11", "12", "13", "14", "hilar"]
        n2_stations = ["1", "2", "3", "4", "4r", "4l", "5", "6", "7", "8", "9", "subcarinal"]

        has_n1 = False
        has_n2 = False
        has_n3 = False

        for s in positive_stations:
            s_lower = s.lower()
            if s_lower in n2_stations or s == "7":
                has_n2 = True
            elif s_lower in n1_stations:
                has_n1 = True

        if has_n3:
            return ("N3", "Contralateral mediastinal, contralateral hilar, or supraclavicular lymph node metastasis", ";".join(node_findings))
        elif has_n2:
            return ("N2", "Ipsilateral mediastinal and/or subcarinal lymph node metastasis", ";".join(node_findings))
        elif has_n1:
            return ("N1", "Ipsilateral peribronchial, hilar, and/or intrapulmonary lymph node metastasis", ";".join(node_findings))

    # If EBUS or mediastinoscopy was negative and no positive nodes
    if has_ebus or has_mediastinoscopy:
        return ("N0", "No regional lymph node metastasis", ";".join(node_findings))

    # If CT shows no lymphadenopathy
    if any("no mediastinal" in f.lower() or "no hilar" in f.lower() for f in node_findings):
        return ("cN0", "No regional lymph node metastasis (clinical, based on imaging)", ";".join(node_findings))

    return ("NX", "Regional lymph nodes cannot be assessed", ";".join(node_findings))


def determine_m_category(examinations: list, diagnoses: list) -> tuple:
    """
    Determine M category for lung cancer.

    Must distinguish between:
    - True lung cancer metastases (M1)
    - Separate synchronous primary tumors (M0)

    Returns (m_category, m_description, m_reasoning)
    """
    distant_sites = []
    lung_met_sites = []

    for exam in examinations:
        item_name = exam.get("exam_item_name", "").lower()
        findings = exam.get("exam_findings", "").lower()
        conclusion = exam.get("exam_conclusion", "").lower()
        text = findings + " " + conclusion

        # Check PET-CT for distant metastasis
        if "pet" in item_name:
            if "no additional hypermetabolic" in text or "no distant metastasis" in text or "no other hypermetabolic" in text:
                distant_sites.append({"site": "none", "type": "negative_pet", "detail": "PET-CT: No distant metastasis identified"})
            elif "distant metastasis" in text or "extrathoracic" in text:
                lung_met_sites.append("distant")
                distant_sites.append({"site": "distant", "type": "lung_met", "detail": "PET-CT: Distant metastasis identified"})

        # Check for pleural effusion/nodules (M1a)
        if "pleural effusion" in text or "pleural nodule" in text or "pleural metastasis" in text:
            lung_met_sites.append("pleura")
            distant_sites.append({"site": "pleura", "type": "lung_met_m1a", "detail": "Malignant pleural involvement (M1a)"})

        # Check for contralateral lung nodules (M1a)
        if "contralateral lung" in text or "contralateral nodule" in text:
            lung_met_sites.append("contralateral_lung")
            distant_sites.append({"site": "contralateral_lung", "type": "lung_met_m1a", "detail": "Contralateral lung nodule (M1a)"})

        # Check liver - distinguish from separate primary
        if "liver" in text:
            if any(phrase in text for phrase in ["hepatocellular carcinoma", "hcc", "arterial phase hyperenhancement", "washout"]):
                distant_sites.append({"site": "liver", "type": "separate_primary", "detail": "Liver: Separate primary HCC (not lung metastasis)"})
            elif "metastatic" in text or "metastasis" in text:
                lung_met_sites.append("liver")
                distant_sites.append({"site": "liver", "type": "lung_met", "detail": "Liver metastasis from lung cancer"})

        # Check for brain/bone/adrenal metastases
        for organ in ["brain", "bone", "adrenal"]:
            if organ in text and ("metastasis" in text or "metastatic" in text or "lesion" in text):
                lung_met_sites.append(organ)
                distant_sites.append({"site": organ, "type": "lung_met", "detail": f"{organ.capitalize()}: Possible lung cancer metastasis"})

    # Also check diagnoses
    for diag in diagnoses:
        diag_name = diag.get("diagnosis_name", "").lower()
        if "lung" in diag_name:
            if "m0" in diag_name:
                return ("M0", "No distant metastasis", "Diagnosis confirms M0")
            elif "m1" in diag_name:
                if "m1a" in diag_name:
                    return ("M1a", "Separate tumor nodule(s) in contralateral lung; pleural nodules; malignant effusion", "Diagnosis confirms M1a")
                elif "m1b" in diag_name:
                    return ("M1b", "Single extrathoracic metastasis in a single organ", "Diagnosis confirms M1b")
                elif "m1c" in diag_name:
                    return ("M1c", "Multiple extrathoracic metastases", "Diagnosis confirms M1c")

    # Determine M category from findings
    lung_met_sites = list(set(lung_met_sites))

    if not lung_met_sites:
        reasoning_parts = []
        for site in distant_sites:
            if site["type"] == "separate_primary":
                reasoning_parts.append(site["detail"])
            elif site["type"] == "negative_pet":
                reasoning_parts.append(site["detail"])

        reasoning = "; ".join(reasoning_parts) if reasoning_parts else "No evidence of distant metastasis"
        return ("M0", "No distant metastasis", reasoning)

    # Check for M1a features
    m1a_sites = [s for s in lung_met_sites if s in ["pleura", "contralateral_lung"]]
    extrathoracic_sites = [s for s in lung_met_sites if s not in ["pleura", "contralateral_lung"]]

    if m1a_sites and not extrathoracic_sites:
        return ("M1a", "Separate tumor nodule(s) in contralateral lung; pleural nodules; malignant effusion",
                f"M1a features: {', '.join(m1a_sites)}")
    elif len(extrathoracic_sites) == 1 and not m1a_sites:
        return ("M1b", "Single extrathoracic metastasis in a single organ",
                f"Single extrathoracic site: {extrathoracic_sites[0]}")
    else:
        return ("M1c", "Multiple extrathoracic metastases in one or more organs",
                f"Metastatic sites: {', '.join(lung_met_sites)}")


def determine_stage_group(t_cat: str, n_cat: str, m_cat: str) -> tuple:
    """
    Determine AJCC 8th Edition anatomic stage/prognostic group.

    Returns (stage_group, stage_description)
    """
    # M1 stages
    if m_cat == "M1a":
        return ("IVA", "Any T, Any N, M1a")
    elif m_cat in ["M1b", "M1c"]:
        return ("IVB", "Any T, Any N, M1b/M1c")

    # Normalize T and N
    t_base = t_cat.replace("c", "").replace("p", "") if t_cat not in ["TX", "NX"] else t_cat
    n_base = n_cat.replace("c", "").replace("p", "") if n_cat not in ["NX"] else n_cat

    # M0 staging - build a lookup
    # Format: (t_category, n_category) -> (stage, description)
    stage_lookup = {
        ("T1a", "N0"): ("IA1", "T1a, N0, M0"),
        ("T1b", "N0"): ("IA2", "T1b, N0, M0"),
        ("T1c", "N0"): ("IA3", "T1c, N0, M0"),
        ("T2a", "N0"): ("IB", "T2a, N0, M0"),
        ("T2b", "N0"): ("IIA", "T2b, N0, M0"),
        ("T1a", "N1"): ("IIB", "T1a, N1, M0"),
        ("T1b", "N1"): ("IIB", "T1b, N1, M0"),
        ("T1c", "N1"): ("IIB", "T1c, N1, M0"),
        ("T2a", "N1"): ("IIB", "T2a, N1, M0"),
        ("T2b", "N1"): ("IIB", "T2b, N1, M0"),
        ("T3", "N0"): ("IIB", "T3, N0, M0"),
        ("T1a", "N2"): ("IIIA", "T1a, N2, M0"),
        ("T1b", "N2"): ("IIIA", "T1b, N2, M0"),
        ("T1c", "N2"): ("IIIA", "T1c, N2, M0"),
        ("T2a", "N2"): ("IIIA", "T2a, N2, M0"),
        ("T2b", "N2"): ("IIIA", "T2b, N2, M0"),
        ("T3", "N1"): ("IIIA", "T3, N1, M0"),
        ("T4", "N0"): ("IIIA", "T4, N0, M0"),
        ("T4", "N1"): ("IIIA", "T4, N1, M0"),
        ("T1a", "N3"): ("IIIB", "T1a, N3, M0"),
        ("T1b", "N3"): ("IIIB", "T1b, N3, M0"),
        ("T1c", "N3"): ("IIIB", "T1c, N3, M0"),
        ("T2a", "N3"): ("IIIB", "T2a, N3, M0"),
        ("T2b", "N3"): ("IIIB", "T2b, N3, M0"),
        ("T3", "N2"): ("IIIB", "T3, N2, M0"),
        ("T4", "N2"): ("IIIB", "T4, N2, M0"),
        ("T3", "N3"): ("IIIC", "T3, N3, M0"),
        ("T4", "N3"): ("IIIC", "T4, N3, M0"),
    }

    result = stage_lookup.get((t_base, n_base))
    if result:
        return result

    return ("Unknown", "Unable to determine stage group")


async def calculate_lung_tnm(patient_id: str) -> dict:
    """Main function to calculate lung cancer TNM stage."""

    # Step 1: Get patient data
    data = await get_patient_data(patient_id)

    # Step 2: Find relevant examination reports
    tumor_size = None
    ct_findings = ""
    ct_conclusion = ""
    pet_findings = ""
    pet_conclusion = ""
    biopsy_findings = ""
    biopsy_conclusion = ""

    for exam in data["examinations"]:
        item_name = exam.get("exam_item_name", "").lower()
        findings = exam.get("exam_findings", "")
        conclusion = exam.get("exam_conclusion", "")

        # CT Chest - for tumor size and local features
        if "ct" in item_name and "chest" in item_name:
            ct_findings = findings
            ct_conclusion = conclusion
            size = extract_tumor_size(findings + " " + conclusion)
            if size is not None:
                tumor_size = size

        # PET-CT - for metabolic activity and distant mets
        if "pet" in item_name:
            pet_findings = findings
            pet_conclusion = conclusion
            size = extract_tumor_size(findings + " " + conclusion)
            if size is not None and tumor_size is None:
                tumor_size = size

        # Biopsy - for confirmation of primary
        if "biopsy" in item_name and ("lung" in item_name or "lobe" in item_name or "nodule" in item_name):
            biopsy_findings = findings
            biopsy_conclusion = conclusion

        # Also check pathology reports for lung primary
        if exam.get("exam_type", "").lower() == "pathology" and "lung" in (findings + " " + conclusion).lower():
            if not biopsy_findings:
                biopsy_findings = findings
                biopsy_conclusion = conclusion

    # Step 3: Determine T category
    t_category, t_description, t_size = determine_t_category(
        ct_findings + " " + pet_findings,
        ct_conclusion + " " + pet_conclusion,
        tumor_size
    )

    # Step 4: Determine N category
    n_category, n_description, n_reasoning = determine_n_category(
        data["examinations"], data["diagnoses"]
    )

    # Step 5: Determine M category
    m_category, m_description, m_reasoning = determine_m_category(
        data["examinations"], data["diagnoses"]
    )

    # Step 6: Determine stage group
    stage_group, stage_description = determine_stage_group(t_category, n_category, m_category)

    # Build result
    result = {
        "patient_id": patient_id,
        "t_category": t_category,
        "t_description": t_description,
        "tumor_size_cm": t_size,
        "n_category": n_category,
        "n_description": n_description,
        "n_reasoning": n_reasoning,
        "m_category": m_category,
        "m_description": m_description,
        "m_reasoning": m_reasoning,
        "stage_group": stage_group,
        "stage_description": stage_description,
        "ct_findings": ct_findings,
        "ct_conclusion": ct_conclusion,
        "pet_conclusion": pet_conclusion,
        "biopsy_conclusion": biopsy_conclusion
    }

    return result


def main():
    parser = argparse.ArgumentParser(description="Lung Cancer TNM Staging - AJCC 2017")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    result = asyncio.run(calculate_lung_tnm(args.patient_id))

    # Print formatted output
    print("=" * 60)
    print("LUNG CANCER TNM STAGING - AJCC 8th Edition (2017)")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print("-" * 60)
    print(f"\nT Category: {result['t_category']}")
    print(f"  Description: {result['t_description']}")
    if result['tumor_size_cm'] is not None:
        print(f"  Tumor Size: {result['tumor_size_cm']} cm")
    print(f"\nN Category: {result['n_category']}")
    print(f"  Description: {result['n_description']}")
    print(f"  Reasoning: {result['n_reasoning']}")
    print(f"\nM Category: {result['m_category']}")
    print(f"  Description: {result['m_description']}")
    print(f"  Reasoning: {result['m_reasoning']}")
    print("-" * 60)
    print(f"\nAJCC Stage Group: {result['stage_group']}")
    print(f"  Description: {result['stage_description']}")
    print("-" * 60)
    print(f"\nKey Findings:")
    print(f"  CT Chest: {result['ct_conclusion']}")
    print(f"  PET-CT: {result['pet_conclusion']}")
    print(f"  Biopsy: {result['biopsy_conclusion']}")
    print("=" * 60)

    # Also output JSON for programmatic use
    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()