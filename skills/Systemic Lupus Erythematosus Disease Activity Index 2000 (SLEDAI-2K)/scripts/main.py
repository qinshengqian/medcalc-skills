#!/usr/bin/env python3
"""
Systemic Lupus Erythematosus Disease Activity Index 2000 (SLEDAI-2K) Calculator

Calculates the SLEDAI-2K score based on clinical and laboratory data
retrieved from the EHR database for a given patient.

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


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP and return result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    rows = json.loads(result)
    return rows[0]["result"] if rows else []


async def get_admission_record(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve admission record for clinical context."""
    query = f"""
    SELECT chief_complaints, present_illness, physical_examination,
           accessory_examination, admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
    ORDER BY create_time DESC LIMIT 1
    """
    rows = await execute_sql(manager, query)
    return rows[0] if rows else {}


async def get_lab_results(manager: MCPManager, patient_id: str) -> list:
    """Retrieve all laboratory results for the patient."""
    query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
    """
    return await execute_sql(manager, query)


async def get_examination_reports(manager: MCPManager, patient_id: str) -> list:
    """Retrieve examination reports for the patient."""
    query = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, exam_abnormal_flag
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
    """
    return await execute_sql(manager, query)


async def get_vital_signs(manager: MCPManager, patient_id: str) -> list:
    """Retrieve vital signs for the patient."""
    query = f"""
    SELECT temperature, systolic_pressure, diastolic_pressure, pulse, heart_rate, breathe
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
    ORDER BY measure_time DESC LIMIT 1
    """
    return await execute_sql(manager, query)


async def get_diagnostic_records(manager: MCPManager, patient_id: str) -> list:
    """Retrieve diagnostic records for the patient."""
    query = f"""
    SELECT diagnosis_name, diagnosis_class_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
    """
    return await execute_sql(manager, query)


def text_contains_keywords(text: str, keywords: list, negation_check: bool = False) -> bool:
    """Check if any keyword appears in text (case-insensitive).
    If negation_check is True, only return True if the keyword is NOT negated
    (i.e., not preceded by 'no', 'without', 'absent', 'negative for', 'denies', 'not').
    Uses sentence-level negation: splits text into sentences and checks for negation
    within the same sentence as the keyword.
    """
    if not text:
        return False
    text_lower = text.lower()
    
    # Split into sentences for negation checking
    sentences = re.split(r'[.;]\s*', text_lower)
    
    for kw in keywords:
        kw_lower = kw.lower()
        for sentence in sentences:
            if kw_lower in sentence:
                if negation_check:
                    # Check the sentence for negation words before the keyword
                    idx = sentence.find(kw_lower)
                    prefix = sentence[:idx]
                    negated = bool(re.search(
                        r'\b(no|without|absent|negative for|denies?|not|none|no evidence of)\b',
                        prefix
                    ))
                    if not negated:
                        return True
                else:
                    return True
    return False


def get_lab_value(lab_results: list, item_patterns: list) -> dict:
    """Find a lab result matching any of the given patterns (case-insensitive substring)."""
    for pattern in item_patterns:
        for lab in lab_results:
            name = lab.get("test_item_name", "")
            if pattern.lower() in name.lower():
                return lab
    return {}


def parse_numeric_result(result_str: str) -> float:
    """Parse a numeric value from a lab result string."""
    if not result_str:
        return None
    try:
        # Handle values like "38", "12.5", "<5"
        cleaned = re.sub(r'[<>]', '', str(result_str).strip())
        return float(cleaned)
    except (ValueError, TypeError):
        return None


def calculate_sledai_2k(
    admission: dict,
    lab_results: list,
    exam_reports: list,
    vitals: list,
    diagnostics: list,
) -> dict:
    """
    Calculate SLEDAI-2K score based on gathered patient data.

    Returns a dict with:
    - score: total SLEDAI-2K score
    - category: activity category
    - active_descriptors: list of active descriptor names with scores
    - details: per-descriptor assessment
    """

    # Combine all clinical text for keyword search
    clinical_text_parts = []
    for field in ["chief_complaints", "present_illness", "physical_examination",
                  "accessory_examination", "admission_diagnosis", "initial_diagnosis"]:
        val = admission.get(field, "")
        if val:
            clinical_text_parts.append(str(val))

    for exam in exam_reports:
        for field in ["exam_findings", "exam_conclusion"]:
            val = exam.get(field, "")
            if val:
                clinical_text_parts.append(str(val))

    for diag in diagnostics:
        val = diag.get("diagnosis_name", "")
        if val:
            clinical_text_parts.append(str(val))

    combined_text = " ".join(clinical_text_parts)

    # Vital signs
    temp = None
    if vitals:
        try:
            temp = float(vitals[0].get("temperature", 0))
        except (ValueError, TypeError):
            temp = None

    # ---- SLEDAI-2K Descriptors Assessment ----
    descriptors = []

    # === 8-point descriptors ===

    # 1. Seizure
    seizure = text_contains_keywords(combined_text, ["seizure", "convulsion", "epileptic"])
    descriptors.append({"name": "Seizure", "weight": 8, "present": seizure})

    # 2. Psychosis
    psychosis = text_contains_keywords(combined_text, ["psychosis", "hallucination", "delusion", "psychotic"])
    descriptors.append({"name": "Psychosis", "weight": 8, "present": psychosis})

    # 3. Organic brain syndrome
    obs = text_contains_keywords(combined_text, ["organic brain syndrome", "altered consciousness",
                                                  "disorientation", "cognitive impairment",
                                                  "encephalopathy"])
    descriptors.append({"name": "Organic brain syndrome", "weight": 8, "present": obs})

    # 4. Visual disturbance
    visual = text_contains_keywords(combined_text, ["visual disturbance", "retinal vasculitis",
                                                     "cotton wool spot", "retinal hemorrhage",
                                                     "serous exudate", "optic neuritis"])
    descriptors.append({"name": "Visual disturbance", "weight": 8, "present": visual})

    # 5. Cranial nerve disorder
    cranial = text_contains_keywords(combined_text, ["cranial nerve", "facial palsy",
                                                      "facial nerve palsy", "oculomotor",
                                                      "trigeminal neuropathy"])
    descriptors.append({"name": "Cranial nerve disorder", "weight": 8, "present": cranial})

    # 6. Lupus headache
    lupus_headache = text_contains_keywords(combined_text, ["lupus headache", "severe persistent headache"])
    descriptors.append({"name": "Lupus headache", "weight": 8, "present": lupus_headache})

    # 7. Cerebrovascular accident
    cva = text_contains_keywords(combined_text, ["cerebrovascular accident", "stroke",
                                                  "cerebral infarction", "cerebral hemorrhage",
                                                  "CVA"])
    descriptors.append({"name": "Cerebrovascular accident", "weight": 8, "present": cva})

    # 8. Vasculitis
    vasculitis = text_contains_keywords(combined_text, ["vasculitis", "ulceration", "gangrene",
                                                         "digital infarct", "palpable purpura",
                                                         "livedo vasculitis"])
    descriptors.append({"name": "Vasculitis", "weight": 8, "present": vasculitis})

    # === 4-point descriptors ===

    # 9. Arthritis (≥2 joints with effusion, tenderness, or warmth)
    arthritis = text_contains_keywords(combined_text, ["synovitis", "arthritis", "joint swelling",
                                                        "joint inflammation", "tender joints",
                                                        "swollen joints", "joint effusion"])
    # Also check for explicit joint counts
    if not arthritis:
        arthritis = text_contains_keywords(combined_text, ["TJC", "SJC", "tender joint", "swollen joint"])
    descriptors.append({"name": "Arthritis", "weight": 4, "present": arthritis})

    # 10. Myositis
    myositis = text_contains_keywords(combined_text, ["myositis", "muscle weakness", "elevated CPK",
                                                       "elevated CK", "polymyositis", "dermatomyositis"])
    descriptors.append({"name": "Myositis", "weight": 4, "present": myositis})

    # 11. Urinary casts
    urinary_casts = text_contains_keywords(combined_text, ["urinary cast", "cast", "red blood cell cast",
                                                            "granular cast", "heme-granular cast"],
                                             negation_check=True)
    descriptors.append({"name": "Urinary casts", "weight": 4, "present": urinary_casts})

    # 12. Hematuria (>5 RBC/hpf)
    hematuria = text_contains_keywords(combined_text, ["hematuria", "blood in urine", "RBC in urine"],
                                        negation_check=True)
    descriptors.append({"name": "Hematuria", "weight": 4, "present": hematuria})

    # 13. Proteinuria (>0.5g/24h or significant proteinuria)
    proteinuria = text_contains_keywords(combined_text, ["proteinuria", "significant proteinuria"],
                                          negation_check=True)
    # Also check lab results for proteinuria
    protein_lab = get_lab_value(lab_results, ["urine protein", "24-hour protein", "24h protein", "protein/creatinine"])
    if not protein_lab:
        # Try 'protein' but exclude CRP matches
        for lab in lab_results:
            name = (lab.get("test_item_name") or "").lower()
            if "protein" in name and "c-reactive" not in name and "crp" not in name and "reactive" not in name:
                protein_lab = lab
                break
    if protein_lab:
        val = parse_numeric_result(protein_lab.get("test_result", ""))
        if val is not None and val > 0.5:
            proteinuria = True
    descriptors.append({"name": "Proteinuria", "weight": 4, "present": proteinuria})

    # 14. Pyuria (>5 WBC/hpf)
    pyuria = text_contains_keywords(combined_text, ["pyuria", "WBC in urine"],
                                     negation_check=True)
    descriptors.append({"name": "Pyuria", "weight": 4, "present": pyuria})

    # 15. Rash
    rash = text_contains_keywords(combined_text, ["rash", "malar rash", "discoid rash",
                                                   "cutaneous lupus"],
                                  negation_check=True)
    descriptors.append({"name": "Rash", "weight": 4, "present": rash})

    # 16. Alopecia
    alopecia = text_contains_keywords(combined_text, ["alopecia", "hair loss"],
                                      negation_check=True)
    descriptors.append({"name": "Alopecia", "weight": 4, "present": alopecia})

    # 17. Mucosal ulcers
    mucosal_ulcers = text_contains_keywords(combined_text, ["mucosal ulcer", "oral ulcer",
                                                             "nasal ulcer"],
                                             negation_check=True)
    descriptors.append({"name": "Mucosal ulcers", "weight": 4, "present": mucosal_ulcers})

    # 18. Pleurisy
    pleurisy = text_contains_keywords(combined_text, ["pleurisy", "pleuritic", "pleural effusion",
                                                       "pleural rub"])
    descriptors.append({"name": "Pleurisy", "weight": 4, "present": pleurisy})

    # 19. Pericarditis
    pericarditis = text_contains_keywords(combined_text, ["pericarditis", "pericardial effusion",
                                                           "pericardial rub"])
    descriptors.append({"name": "Pericarditis", "weight": 4, "present": pericarditis})

    # 20. Low complement (C3, C4, or CH50 below normal)
    low_complement = False
    # Check clinical text
    if text_contains_keywords(combined_text, ["low complement", "decreased complement",
                                               "complement low", "hypocomplementemia"]):
        low_complement = True
    # Check if explicitly normal
    if text_contains_keywords(combined_text, ["complement within reference", "complement normal",
                                               "C3/C4 within", "C3 normal", "C4 normal"]):
        low_complement = False
    # Check lab results
    c3_lab = get_lab_value(lab_results, ["C3", "complement C3", "complement 3"])
    c4_lab = get_lab_value(lab_results, ["C4", "complement C4", "complement 4"])
    ch50_lab = get_lab_value(lab_results, ["CH50", "total complement"])
    for comp_lab in [c3_lab, c4_lab, ch50_lab]:
        if comp_lab:
            val = parse_numeric_result(comp_lab.get("test_result", ""))
            low = comp_lab.get("normal_low")
            high = comp_lab.get("normal_high")
            if val is not None and high is not None:
                if val < float(high):
                    pass  # Within normal
                else:
                    low_complement = True
            abn = comp_lab.get("abnormal_flag", "")
            if str(abn).upper() == "L":
                low_complement = True
    descriptors.append({"name": "Low complement", "weight": 4, "present": low_complement})

    # 21. Increased DNA binding (anti-dsDNA elevated)
    increased_dna = False
    dsdna_lab = get_lab_value(lab_results, ["dsDNA", "anti-dsDNA", "double-stranded DNA"])
    if dsdna_lab:
        result_str = str(dsdna_lab.get("test_result", "")).strip().lower()
        if result_str in ["positive", "elevated", "high"]:
            increased_dna = True
        elif result_str in ["negative", "normal", "not detected"]:
            increased_dna = False
        else:
            val = parse_numeric_result(dsdna_lab.get("test_result", ""))
            high = dsdna_lab.get("normal_high")
            if val is not None and high is not None:
                if val > float(high):
                    increased_dna = True
            abn = dsdna_lab.get("abnormal_flag", "")
            if str(abn).upper() == "H":
                increased_dna = True
    # Also check clinical text
    if text_contains_keywords(combined_text, ["dsDNA positive", "dsDNA elevated",
                                               "anti-dsDNA positive", "increased DNA binding"]):
        increased_dna = True
    if text_contains_keywords(combined_text, ["dsDNA negative", "anti-dsDNA negative"]):
        increased_dna = False
    descriptors.append({"name": "Increased DNA binding", "weight": 4, "present": increased_dna})

    # 22. Fever (>38°C)
    fever = False
    if temp is not None and temp > 38.0:
        fever = True
    if text_contains_keywords(combined_text, ["fever", "pyrexia", "temperature >38"]):
        # Only count if not obviously excluded
        if not text_contains_keywords(combined_text, ["no fever", "afebrile"]):
            fever = True
    descriptors.append({"name": "Fever", "weight": 4, "present": fever})

    # 23. Thrombocytopenia (platelet <100 × 10⁹/L)
    thrombocytopenia = False
    plt_lab = get_lab_value(lab_results, ["platelet", "PLT", "thrombocyte"])
    if plt_lab:
        val = parse_numeric_result(plt_lab.get("test_result", ""))
        if val is not None and val < 100:
            thrombocytopenia = True
        abn = plt_lab.get("abnormal_flag", "")
        if str(abn).upper() == "L":
            thrombocytopenia = True
    if text_contains_keywords(combined_text, ["thrombocytopenia", "low platelet"]):
        thrombocytopenia = True
    if text_contains_keywords(combined_text, ["platelet normal", "platelet within reference",
                                               "CBC within reference"]):
        thrombocytopenia = False
    descriptors.append({"name": "Thrombocytopenia", "weight": 4, "present": thrombocytopenia})

    # 24. Leukopenia (WBC <3 × 10⁹/L and/or lymphopenia <1 × 10⁹/L)
    leukopenia = False
    wbc_lab = get_lab_value(lab_results, ["WBC", "white blood cell", "leukocyte"])
    lymph_lab = get_lab_value(lab_results, ["lymphocyte", "LYM", "absolute lymphocyte"])
    if wbc_lab:
        val = parse_numeric_result(wbc_lab.get("test_result", ""))
        if val is not None and val < 3:
            leukopenia = True
        abn = wbc_lab.get("abnormal_flag", "")
        if str(abn).upper() == "L":
            leukopenia = True
    if lymph_lab:
        val = parse_numeric_result(lymph_lab.get("test_result", ""))
        if val is not None and val < 1:
            leukopenia = True
    if text_contains_keywords(combined_text, ["leukopenia", "low WBC", "lymphopenia"]):
        leukopenia = True
    if text_contains_keywords(combined_text, ["WBC within reference", "CBC within reference",
                                               "WBC normal"]):
        leukopenia = False
    descriptors.append({"name": "Leukopenia", "weight": 4, "present": leukopenia})

    # ---- Calculate Total Score ----
    total_score = 0
    active_descriptors = []
    details = []

    for desc in descriptors:
        if desc["present"]:
            total_score += desc["weight"]
            active_descriptors.append(f"{desc['name']} ({desc['weight']} pts)")
        details.append({
            "descriptor": desc["name"],
            "weight": desc["weight"],
            "present": desc["present"],
            "points": desc["weight"] if desc["present"] else 0
        })

    # Activity category
    if total_score == 0:
        category = "No activity"
    elif total_score <= 5:
        category = "Mild activity"
    elif total_score <= 10:
        category = "Moderate activity"
    elif total_score <= 19:
        category = "High activity"
    else:
        category = "Very high activity"

    return {
        "score": total_score,
        "category": category,
        "active_descriptors": active_descriptors,
        "details": details
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate SLEDAI-2K score for a patient"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID to calculate SLEDAI-2K for"
    )
    args = parser.parse_args()

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Gather patient data
        admission = await get_admission_record(manager, args.patient_id)
        lab_results = await get_lab_results(manager, args.patient_id)
        exam_reports = await get_examination_reports(manager, args.patient_id)
        vitals = await get_vital_signs(manager, args.patient_id)
        diagnostics = await get_diagnostic_records(manager, args.patient_id)

        # Calculate SLEDAI-2K
        result = calculate_sledai_2k(admission, lab_results, exam_reports, vitals, diagnostics)

        # Output
        print("=" * 60)
        print("SLEDAI-2K (Systemic Lupus Erythematosus Disease Activity Index 2000)")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print(f"Total SLEDAI-2K Score: {result['score']}")
        print(f"Activity Category: {result['category']}")
        print()
        print("Active Descriptors:")
        if result["active_descriptors"]:
            for desc in result["active_descriptors"]:
                print(f"  - {desc}")
        else:
            print("  None")
        print()
        print("All Descriptors:")
        for d in result["details"]:
            status = "PRESENT" if d["present"] else "Absent"
            print(f"  {d['descriptor']:30s} | Weight: {d['weight']} | {status:8s} | Points: {d['points']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
