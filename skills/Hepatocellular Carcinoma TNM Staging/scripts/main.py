#!/usr/bin/env python3
"""
Hepatocellular Carcinoma TNM Staging Calculator
AJCC 8th Edition

Determines TNM stage for hepatocellular carcinoma based on:
- Tumor size, number, and vascular invasion (T category)
- Regional lymph node involvement (N category)
- Distant metastasis (M category)
"""

import os
import re
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


def determine_t_category(tumor_size_cm=None, tumor_count=1, vascular_invasion=False,
                         major_vessel_invasion=False, adjacent_organ_invasion=False,
                         visceral_peritoneum_perforation=False):
    """
    Determine T category based on AJCC 8th edition criteria.

    T1a: Solitary tumor ≤2 cm, with or without vascular invasion
    T1b: Solitary tumor >2 cm without vascular invasion
    T2:  Solitary tumor >2 cm with vascular invasion, OR multiple tumors, none >5 cm
    T3:  Multiple tumors, at least one >5 cm
    T4:  Major vessel involvement, adjacent organ invasion, or visceral peritoneum perforation
    """
    # Check T4 first (most severe)
    if major_vessel_invasion or adjacent_organ_invasion or visceral_peritoneum_perforation:
        return "T4"

    # Multiple tumors
    if tumor_count > 1:
        if tumor_size_cm is not None and tumor_size_cm > 5:
            return "T3"
        else:
            return "T2"

    # Solitary tumor
    if tumor_count == 1:
        if tumor_size_cm is not None and tumor_size_cm <= 2:
            return "T1a"
        elif tumor_size_cm is not None and tumor_size_cm > 2:
            if vascular_invasion:
                return "T2"
            else:
                return "T1b"
        else:
            # Size unknown
            if vascular_invasion:
                return "T2"
            else:
                return "TX"

    return "TX"


def determine_n_category(nodal_involvement=False):
    """Determine N category."""
    return "N1" if nodal_involvement else "N0"


def determine_m_category(distant_metastasis=False):
    """Determine M category."""
    return "M1" if distant_metastasis else "M0"


def determine_overall_stage(t_category, n_category, m_category):
    """
    Determine overall AJCC 8th edition stage group for HCC.

    Stage IA:   T1a, N0, M0
    Stage IB:   T1b, N0, M0
    Stage II:   T2, N0, M0
    Stage IIIA: T3, N0, M0
    Stage IIIB: T4, N0, M0
    Stage IVA:  Any T, N1, M0
    Stage IVB:  Any T, Any N, M1
    """
    if m_category == "M1":
        return "Stage IVB"
    if n_category == "N1":
        return "Stage IVA"

    stage_map = {
        "T1a": "Stage IA",
        "T1b": "Stage IB",
        "T2": "Stage II",
        "T3": "Stage IIIA",
        "T4": "Stage IIIB",
    }
    return stage_map.get(t_category, "Stage Unknown")


def extract_size_from_text(text):
    """Extract tumor sizes in cm from clinical text, returning the largest.
    Uses context-aware extraction to prioritize sizes associated with tumor/lesion keywords
    and avoid picking up unrelated measurements (e.g., spleen size)."""
    # Non-tumor keywords to exclude
    non_tumor_keywords = ['spleen', 'splenic', 'kidney', 'renal', 'aorta', 'aortic',
                          'gallbladder', 'pancreas', 'pancreatic', 'bladder',
                          'uterus', 'uterine', 'ovary', 'ovarian', 'prostate']
    # Tumor-associated keywords to prioritize
    tumor_keywords = ['tumor', 'tumour', 'lesion', 'mass', 'nodule', 'neoplasm',
                      'carcinoma', 'hcc', 'hepatic lesion', 'hepatic mass',
                      'liver lesion', 'liver mass', 'hyperenhancing', 'enhancing']

    tumor_sizes_cm = []
    non_tumor_sizes_cm = []

    # Find all size mentions with surrounding context (100 chars before)
    # Look for sizes in mm with context
    for match in re.finditer(r'(.{0,100})(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE):
        context = match.group(1).lower()
        size_cm = float(match.group(2)) / 10.0
        is_non_tumor = any(kw in context for kw in non_tumor_keywords)
        is_tumor = any(kw in context for kw in tumor_keywords)
        if is_non_tumor and not is_tumor:
            non_tumor_sizes_cm.append(size_cm)
        else:
            tumor_sizes_cm.append(size_cm)

    # Look for sizes in cm with context
    for match in re.finditer(r'(.{0,100})(\d+(?:\.\d+)?)\s*cm', text, re.IGNORECASE):
        context = match.group(1).lower()
        size_cm = float(match.group(2))
        is_non_tumor = any(kw in context for kw in non_tumor_keywords)
        is_tumor = any(kw in context for kw in tumor_keywords)
        if is_non_tumor and not is_tumor:
            non_tumor_sizes_cm.append(size_cm)
        else:
            tumor_sizes_cm.append(size_cm)

    # Prefer tumor-associated sizes; fall back to all sizes
    if tumor_sizes_cm:
        return max(tumor_sizes_cm)
    if non_tumor_sizes_cm:
        # If only non-tumor sizes found, don't use them as they're likely not tumor measurements
        return None
    return None


def check_keyword_present(text, positive_patterns, negative_patterns):
    """
    Check if a condition is present in text.
    Returns True if any positive pattern is found and no negative pattern negates it.
    Uses sentence-level analysis with negation word detection to handle cases
    where negation words precede the positive pattern in the same sentence.
    """
    # Negation words that can precede and negate a positive pattern in the same sentence
    negation_words = ['no ', 'not ', 'without ', 'absent ', 'denies ', 'negative for ',
                      'no evidence of ', 'none ', 'free of ']

    # First check explicit negative patterns (highest priority)
    text_lower = text.lower()
    for neg_pattern in negative_patterns:
        if neg_pattern.lower() in text_lower:
            return False

    # Split text into sentences for context-aware negation detection
    sentences = re.split(r'[.!?]\s*', text)

    for sentence in sentences:
        sentence_lower = sentence.lower().strip()
        if not sentence_lower:
            continue

        # Check if any positive pattern exists in this sentence
        matched_pattern = None
        match_pos = None
        for pos_pattern in positive_patterns:
            idx = sentence_lower.find(pos_pattern.lower())
            if idx != -1:
                matched_pattern = pos_pattern
                match_pos = idx
                break

        if matched_pattern is None:
            continue

        # Check if a negation word precedes the positive pattern in this sentence
        text_before_match = sentence_lower[:match_pos]
        is_negated = False
        for neg_word in negation_words:
            neg_idx = text_before_match.rfind(neg_word.lower())
            if neg_idx != -1:
                # Negation word found before the positive pattern
                # Check if there's a coordinating conjunction that might break the negation scope
                between = text_before_match[neg_idx + len(neg_word):]
                # Simple heuristic: if there's a comma or semicolon between, negation might not apply
                # But "No X or Y" means both X and Y are negated
                # Only break on strong sentence boundaries
                is_negated = True
                break

        if not is_negated:
            return True

    return False


async def main():
    parser = argparse.ArgumentParser(description="HCC TNM Staging Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnostic records for HCC diagnosis details
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            AND (diagnosis_name ILIKE '%hepatocellular%' OR diagnosis_name ILIKE '%HCC%'
                 OR diagnosis_name ILIKE '%liver carcinoma%' OR diagnosis_name ILIKE '%liver lesion%')
            ORDER BY diagnosis_time DESC LIMIT 10;
            """
        }
    )

    # Query examination reports - get the BASELINE (initial) exam for staging
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, exam_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%MRI%' OR exam_item_name ILIKE '%liver%')
            AND (exam_findings ILIKE '%hepatocellular%' OR exam_findings ILIKE '%HCC%'
                 OR exam_conclusion ILIKE '%hepatocellular%' OR exam_conclusion ILIKE '%HCC%'
                 OR exam_findings ILIKE '%arterially enhancing%' OR exam_findings ILIKE '%lesion%'
                 OR exam_findings ILIKE '%mass%')
            ORDER BY exam_time ASC LIMIT 5;
            """
        }
    )

    # Convert results to strings for parsing
    diag_text = str(diag_result)
    exam_text = str(exam_result)

    # Combine all text for comprehensive parsing
    all_text = f"{diag_text} {exam_text}"

    # --- Extract tumor size ---
    # Try from diagnostic record first (most reliable for baseline staging)
    tumor_size_cm = extract_size_from_text(diag_text)
    if tumor_size_cm is None:
        tumor_size_cm = extract_size_from_text(exam_text)

    # --- Extract tumor count ---
    tumor_count = 1  # default solitary
    if re.search(r'\b(multiple|multifocal|bilateral|two|three|several)\b', all_text, re.IGNORECASE):
        tumor_count = 2  # indicates multiple
    if re.search(r'\b(single|solitary)\b', all_text, re.IGNORECASE):
        tumor_count = 1

    # --- Extract vascular invasion ---
    vascular_invasion = check_keyword_present(
        all_text,
        ["vascular invasion", "venous invasion", "macrovascular invasion"],
        ["no macrovascular invasion", "no vascular invasion", "without vascular invasion",
         "no venous invasion", "vasculature patent", "veins remain patent",
         "no macrovascular"]
    )

    # --- Extract major vessel invasion (T4) ---
    major_vessel_invasion = check_keyword_present(
        all_text,
        ["thrombus", "thrombosis", "tumor thrombus", "major branch",
         "portal vein invasion", "hepatic vein invasion", "portal vein thromb",
         "hepatic vein thromb"],
        ["no thromb", "patent",
         "no portal or hepatic vein", "no portal vein thromb", "no hepatic vein thromb",
         "no tumor thrombus", "no macrovascular invasion", "without thrombus",
         "without thrombosis", "no vein thromb", "no portal vein invasion",
         "no hepatic vein invasion", "no macrovascular"]
    )

    # --- Extract adjacent organ invasion (T4) ---
    adjacent_organ_invasion = check_keyword_present(
        all_text,
        ["involving adjacent organ", "adjacent organ invasion", "invading",
         "perforation of visceral peritoneum"],
        ["no adjacent organ", "confined to the liver"]
    )

    # --- Extract nodal involvement ---
    nodal_involvement = check_keyword_present(
        all_text,
        ["lymphadenopathy", "nodal metastasis", "positive node", "N1",
         "lymph node metastasis", "regional lymph node", "nodal involvement"],
        ["no lymphadenopathy", "no nodal", "no regional lymphadenopathy",
         "no lymph node", "N0", "no node", "no nodal involvement",
         "no regional lymph node", "no lymphadenopathy or"]
    )

    # --- Extract distant metastasis ---
    distant_metastasis = check_keyword_present(
        all_text,
        ["distant metastasis", "extrahepatic disease", "M1", "metastatic disease",
         "lung metast", "bone metast", "distant disease", "extrahepatic spread",
         "extrahepatic metastasis", "metastases"],
        ["no distant metastasis", "no extrahepatic disease", "no extrahepatic",
         "M0", "no metastas", "no distant disease", "no extrahepatic spread",
         "no extrahepatic metastases", "no extrahepatic disease"]
    )

    # --- Determine TNM categories ---
    t_category = determine_t_category(
        tumor_size_cm=tumor_size_cm,
        tumor_count=tumor_count,
        vascular_invasion=vascular_invasion,
        major_vessel_invasion=major_vessel_invasion,
        adjacent_organ_invasion=adjacent_organ_invasion,
        visceral_peritoneum_perforation=False
    )
    n_category = determine_n_category(nodal_involvement)
    m_category = determine_m_category(distant_metastasis)
    overall_stage = determine_overall_stage(t_category, n_category, m_category)

    # --- Output results ---
    print("=" * 60)
    print("HEPATOCELLULAR CARCINOMA TNM STAGING (AJCC 8th Edition)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Tumor Characteristics ---")
    print(f"Tumor size: {tumor_size_cm} cm" if tumor_size_cm else "Tumor size: Not specified")
    print(f"Number of tumors: {'Single/Solitary' if tumor_count == 1 else 'Multiple'}")
    print(f"Vascular invasion: {'Yes' if vascular_invasion else 'No'}")
    print(f"Major vessel invasion: {'Yes' if major_vessel_invasion else 'No'}")
    print(f"Adjacent organ invasion: {'Yes' if adjacent_organ_invasion else 'No'}")
    print()
    print("--- Nodal/Metastatic Status ---")
    print(f"Regional nodal involvement: {'Yes' if nodal_involvement else 'No'}")
    print(f"Distant metastasis: {'Yes' if distant_metastasis else 'No'}")
    print()
    print("--- TNM Classification ---")
    print(f"T category: {t_category}")
    print(f"N category: {n_category}")
    print(f"M category: {m_category}")
    print()
    print("--- Overall Stage ---")
    print(f"{overall_stage} ({t_category} {n_category} {m_category})")
    print()
    print("--- Interpretation ---")
    interpretations = {
        "Stage IA": "Solitary tumor ≤2 cm without vascular invasion. Excellent prognosis. Often amenable to surgical resection, ablation, or transplant.",
        "Stage IB": "Solitary tumor >2 cm without vascular invasion. Good prognosis. Surgical resection, transplant (within Milan criteria), or locoregional therapy.",
        "Stage II": "Solitary tumor >2 cm with vascular invasion OR multiple tumors ≤5 cm. Intermediate prognosis. May benefit from resection or locoregional therapy (TACE).",
        "Stage IIIA": "Multiple tumors with at least one >5 cm. Advanced local disease. Limited surgical options; locoregional or systemic therapy.",
        "Stage IIIB": "Tumor with major vascular invasion or involvement of adjacent organs. Locally advanced. Systemic therapy or TACE may be considered.",
        "Stage IVA": "Regional lymph node metastasis. Advanced disease. Systemic therapy recommended (e.g., atezolizumab + bevacizumab).",
        "Stage IVB": "Distant metastasis. Metastatic disease. Systemic therapy is primary treatment. Very poor prognosis."
    }
    print(interpretations.get(overall_stage, "Stage determination requires additional clinical information."))
    print("=" * 60)

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
