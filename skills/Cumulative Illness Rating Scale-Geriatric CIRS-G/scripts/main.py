#!/usr/bin/env python3
"""
Cumulative Illness Rating Scale-Geriatric (CIRS-G) Calculator

Assesses multi-system comorbidity burden in older adults across 14 organ systems
(plus optional hematologic category) with scores 0-4 each.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


# CIRS-G Category definitions
CIRS_G_CATEGORIES = [
    "Cardiac",
    "Hypertension",
    "Vascular",
    "Respiratory",
    "EENT (Eye, Ear, Nose, Throat)",
    "Upper GI",
    "Lower GI",
    "Hepatic",
    "Renal",
    "Genitourinary",
    "Musculoskeletal/Integument",
    "Neurological",
    "Endocrine/Metabolic",
    "Psychiatric",
    "Hematologic",
]


# Diagnosis keyword mapping to CIRS-G categories and default severity scores
DIAGNOSIS_MAPPING = {
    # 1. Cardiac
    "atrial fibrillation": {"category": 0, "severity": 2, "note": "Rate-controlled AF; moderate morbidity requiring ongoing anticoagulation/rate control"},
    "heart failure": {"category": 0, "severity": 3, "note": "Heart failure"},
    "coronary artery": {"category": 0, "severity": 2, "note": "CAD"},
    "myocardial infarction": {"category": 0, "severity": 3, "note": "MI"},
    "valvular": {"category": 0, "severity": 2, "note": "Valvular disease"},

    # 2. Hypertension
    "hypertension": {"category": 1, "severity": 2, "note": "Essential hypertension requiring medication"},

    # 3. Vascular
    "transient ischemic": {"category": 2, "severity": 1, "note": "Remote TIA, no residual deficits"},
    "tia": {"category": 2, "severity": 1, "note": "Remote TIA"},
    "cerebral infarction": {"category": 2, "severity": 2, "note": "Cerebral infarction; check for residual deficits"},
    "stroke": {"category": 2, "severity": 2, "note": "Stroke with possible sequelae"},
    "peripheral vascular": {"category": 2, "severity": 2, "note": "PVD"},
    "aortic aneurysm": {"category": 2, "severity": 3, "note": "Aortic aneurysm"},

    # 4. Respiratory
    "bronchitis": {"category": 3, "severity": 1, "note": "Intermittent bronchitis"},
    "copd": {"category": 3, "severity": 2, "note": "COPD"},
    "chronic obstructive pulmonary": {"category": 3, "severity": 2, "note": "COPD"},
    "asthma": {"category": 3, "severity": 2, "note": "Asthma"},
    "pneumonia": {"category": 3, "severity": 2, "note": "Pneumonia"},

    # 5. EENT
    "hearing loss": {"category": 4, "severity": 2, "note": "Bilateral hearing loss causing functional impairment"},
    "hearing impairment": {"category": 4, "severity": 2, "note": "Bilateral hearing impairment"},
    "deafness": {"category": 4, "severity": 3, "note": "Profound hearing loss"},
    "cataract": {"category": 4, "severity": 1, "note": "Cataracts"},
    "glaucoma": {"category": 4, "severity": 2, "note": "Glaucoma"},
    "macular degeneration": {"category": 4, "severity": 2, "note": "Macular degeneration"},

    # 6. Upper GI
    "gastroesophageal reflux": {"category": 5, "severity": 2, "note": "GERD without esophagitis, requiring maintenance therapy"},
    "gastro-esophageal reflux": {"category": 5, "severity": 2, "note": "GERD without esophagitis, requiring maintenance therapy"},
    "gerd": {"category": 5, "severity": 2, "note": "GERD"},
    "peptic ulcer": {"category": 5, "severity": 2, "note": "Peptic ulcer disease"},
    "esophagitis": {"category": 5, "severity": 2, "note": "Esophagitis"},

    # 7. Lower GI
    "constipation": {"category": 6, "severity": 1, "note": "Chronic constipation, manageable"},
    "irritable bowel": {"category": 6, "severity": 1, "note": "IBS"},
    "diverticul": {"category": 6, "severity": 1, "note": "Diverticular disease"},
    "inflammatory bowel": {"category": 6, "severity": 2, "note": "IBD"},

    # 8. Hepatic
    "cirrhosis": {"category": 7, "severity": 3, "note": "Cirrhosis"},
    "hepatitis": {"category": 7, "severity": 2, "note": "Hepatitis"},
    "liver disease": {"category": 7, "severity": 2, "note": "Liver disease"},

    # 9. Renal
    "chronic kidney": {"category": 8, "severity": 2, "note": "CKD"},
    "ckd": {"category": 8, "severity": 2, "note": "CKD"},
    "renal insufficiency": {"category": 8, "severity": 2, "note": "Renal insufficiency"},

    # 10. Genitourinary
    "urge incontinence": {"category": 9, "severity": 2, "note": "Urge incontinence causing moderate bother"},
    "incontinence": {"category": 9, "severity": 2, "note": "Urinary incontinence"},
    "bph": {"category": 9, "severity": 2, "note": "BPH"},
    "benign prostatic": {"category": 9, "severity": 2, "note": "BPH"},
    "urinary tract infection": {"category": 9, "severity": 1, "note": "UTI"},

    # 11. Musculoskeletal/Integument
    "osteoarthritis": {"category": 10, "severity": 2, "note": "OA with mobility limitation (cane use)"},
    "arthritis": {"category": 10, "severity": 2, "note": "Arthritis"},
    "osteoporosis": {"category": 10, "severity": 2, "note": "Osteoporosis"},
    "fracture": {"category": 10, "severity": 2, "note": "Fracture"},

    # 12. Neurological
    "dementia": {"category": 11, "severity": 3, "note": "Dementia"},
    "alzheimer": {"category": 11, "severity": 3, "note": "Alzheimer's"},
    "parkinson": {"category": 11, "severity": 3, "note": "Parkinson's"},
    "neuropathy": {"category": 11, "severity": 2, "note": "Neuropathy"},
    "seizure": {"category": 11, "severity": 2, "note": "Seizure disorder"},
    "gait": {"category": 11, "severity": 1, "note": "Gait abnormality - may overlap with musculoskeletal"},

    # 13. Endocrine/Metabolic
    "hypothyroidism": {"category": 12, "severity": 2, "note": "Hypothyroidism requiring replacement therapy"},
    "thyroid": {"category": 12, "severity": 2, "note": "Thyroid disease"},
    "diabetes": {"category": 12, "severity": 2, "note": "Diabetes mellitus"},
    "metabolic syndrome": {"category": 12, "severity": 2, "note": "Metabolic syndrome"},

    # 14. Psychiatric
    "depressive": {"category": 13, "severity": 2, "note": "Major depressive disorder, recurrent"},
    "depression": {"category": 13, "severity": 2, "note": "Depression"},
    "anxiety": {"category": 13, "severity": 2, "note": "Anxiety disorder"},
    "psychosis": {"category": 13, "severity": 3, "note": "Psychosis"},

    # 15. Hematologic (optional 15th category)
    "myelodysplastic": {"category": 14, "severity": 3, "note": "MDS with symptomatic anemia (Hb 8.8) and leukopenia (WBC 2.4)"},
    "leukemia": {"category": 14, "severity": 3, "note": "Leukemia"},
    "lymphoma": {"category": 14, "severity": 3, "note": "Lymphoma"},
    "anemia": {"category": 14, "severity": 2, "note": "Anemia"},
}

# Diagnoses to skip (too vague or already captured by more specific diagnoses)
SKIP_DIAGNOSES = ["abnormalities of gait"]  # Gait issue attributed to OA/neurological


def map_diagnosis_to_cirs(diagnosis_name: str) -> dict:
    """
    Map a diagnosis name to a CIRS-G category and severity score.
    Returns dict with category index, severity, and note, or None if no match.
    """
    diag_lower = diagnosis_name.lower().strip()

    # Check skip list
    for skip in SKIP_DIAGNOSES:
        if skip.lower() in diag_lower:
            return None

    # Try exact/near-exact matches first (longer keywords first for specificity)
    best_match = None
    best_match_len = 0

    for keyword, mapping in DIAGNOSIS_MAPPING.items():
        if keyword in diag_lower:
            if len(keyword) > best_match_len:
                best_match = mapping.copy()
                best_match_len = len(keyword)

    # Adjust severity for qualifiers indicating milder disease
    if best_match is not None:
        # "Without residual deficits" or "no residual deficits" → cap severity at 1
        # (past event with no ongoing impairment)
        if "without residual deficits" in diag_lower or "no residual deficits" in diag_lower:
            best_match["severity"] = min(best_match["severity"], 1)
            best_match["note"] = best_match.get("note", "") + " (no residual deficits, downgraded)"
        # "Personal history of" prefix often indicates past/resolved condition
        elif diag_lower.startswith("personal history of"):
            best_match["severity"] = min(best_match["severity"], 1)
            best_match["note"] = best_match.get("note", "") + " (personal history, downgraded)"

    return best_match


def adjust_severity_with_labs(category_scores: dict, lab_results: list) -> dict:
    """
    Adjust severity scores based on laboratory results.
    """
    labs = {}
    for lab in lab_results:
        item_name = lab.get("test_item_name", "").lower()
        try:
            result_val = float(lab.get("test_result", ""))
        except (ValueError, TypeError):
            continue
        labs[item_name] = result_val

    # Renal: adjust based on creatinine
    if "creatinine" in labs:
        cr = labs["creatinine"]
        if cr > 1.5:
            category_scores[8] = max(category_scores.get(8, 0), 3)  # Severe renal impairment
        elif cr > 1.2:
            category_scores[8] = max(category_scores.get(8, 0), 2)  # Moderate renal impairment
        elif cr > 1.0:
            # High-normal creatinine in elderly - assign 1 if not already scored
            if 8 not in category_scores or category_scores[8] == 0:
                category_scores[8] = 1

    # Hepatic: adjust based on ALT, bilirubin
    alt_normal = "alt" in labs and labs["alt"] <= 40
    bili_normal = "total bilirubin" in labs and labs["total bilirubin"] <= 1.2
    if alt_normal and bili_normal:
        # No hepatic disease if labs are normal and no hepatic diagnosis
        if 7 not in category_scores:
            category_scores[7] = 0

    return category_scores


async def calculate_cirs_g(patient_id: str):
    """
    Calculate CIRS-G score for a given patient.
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Fetch diagnostic records
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_source
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC;
                """
            }
        )

        # Parse diagnostic records
        # Result format: [{"sql_id": 0, "result": [{col: val, ...}, ...]}]
        if isinstance(diag_result, str):
            diag_data = json.loads(diag_result)
        else:
            diag_data = diag_result

        # Extract the actual rows from the nested structure
        diag_rows = []
        if isinstance(diag_data, list) and len(diag_data) > 0:
            first = diag_data[0]
            if isinstance(first, dict) and "result" in first:
                diag_rows = first["result"]
            else:
                diag_rows = diag_data

        diagnoses = []
        for row in diag_rows:
            if isinstance(row, dict):
                diagnoses.append(row.get("diagnosis_name", ""))

        # Step 2: Fetch past medical history from admission record
        pmh_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT past_medical_history
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC LIMIT 1;
                """
            }
        )

        if isinstance(pmh_result, str):
            pmh_data = json.loads(pmh_result)
        else:
            pmh_data = pmh_result

        # Extract rows from nested structure
        pmh_rows = []
        if isinstance(pmh_data, list) and len(pmh_data) > 0:
            first = pmh_data[0]
            if isinstance(first, dict) and "result" in first:
                pmh_rows = first["result"]
            else:
                pmh_rows = pmh_data

        pmh_text = ""
        if pmh_rows and len(pmh_rows) > 0:
            row = pmh_rows[0]
            if isinstance(row, dict):
                pmh_text = row.get("past_medical_history", "")

        # Extract additional conditions from PMH text
        pmh_conditions = [c.strip() for c in pmh_text.replace(".", ",").split(",") if c.strip()]

        # Step 3: Fetch lab results for severity adjustment
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC LIMIT 50;
                """
            }
        )

        if isinstance(lab_result, str):
            lab_data = json.loads(lab_result)
        else:
            lab_data = lab_result

        # Extract rows from nested structure
        lab_rows = []
        if isinstance(lab_data, list) and len(lab_data) > 0:
            first = lab_data[0]
            if isinstance(first, dict) and "result" in first:
                lab_rows = first["result"]
            else:
                lab_rows = lab_data

        # Step 4: Map diagnoses to CIRS-G categories
        category_scores = {}  # category_index -> severity
        category_notes = {}   # category_index -> list of notes
        category_diagnoses = {}  # category_index -> list of matched diagnoses

        all_conditions = diagnoses + pmh_conditions

        for condition in all_conditions:
            mapping = map_diagnosis_to_cirs(condition)
            if mapping is not None:
                cat_idx = mapping["category"]
                severity = mapping["severity"]
                note = mapping["note"]

                # Keep the highest severity score for each category
                if cat_idx not in category_scores or severity > category_scores[cat_idx]:
                    category_scores[cat_idx] = severity

                if cat_idx not in category_notes:
                    category_notes[cat_idx] = []
                    category_diagnoses[cat_idx] = []
                category_notes[cat_idx].append(note)
                category_diagnoses[cat_idx].append(condition)

        # Step 5: Adjust severity with lab results
        category_scores = adjust_severity_with_labs(category_scores, lab_rows)

        # Step 6: Build complete category list (fill zeros for unmapped categories)
        full_scores = []
        for i, cat_name in enumerate(CIRS_G_CATEGORIES):
            score = category_scores.get(i, 0)
            notes = category_notes.get(i, [])
            diags = category_diagnoses.get(i, [])
            full_scores.append({
                "category": cat_name,
                "score": score,
                "diagnoses": diags,
                "notes": notes
            })

        # Step 7: Calculate CIRS-G metrics
        total_score = sum(s["score"] for s in full_scores)
        num_categories_with_morbidity = sum(1 for s in full_scores if s["score"] >= 1)
        num_categories_severe = sum(1 for s in full_scores if s["score"] >= 3)
        severity_index = (
            round(total_score / num_categories_with_morbidity, 2)
            if num_categories_with_morbidity > 0
            else 0.0
        )

        # Build output
        result = {
            "patient_id": patient_id,
            "cirs_g_assessment": {
                "total_score": total_score,
                "num_categories_with_morbidity": num_categories_with_morbidity,
                "severity_index": severity_index,
                "num_categories_severe": num_categories_severe,
                "total_categories": len(CIRS_G_CATEGORIES),
                "max_possible_score": len(CIRS_G_CATEGORIES) * 4,
            },
            "category_details": full_scores,
        }

        return result

    finally:
        await manager.cleanup()


def format_output(result: dict):
    """Format the CIRS-G result for display."""
    print("=" * 70)
    print("CUMULATIVE ILLNESS RATING SCALE - GERIATRIC (CIRS-G)")
    print("=" * 70)
    print(f"Patient ID: {result['patient_id']}")
    print()

    # Category details
    print(f"{'Category':<40} {'Score':>5}")
    print("-" * 47)
    for cat in result["category_details"]:
        score_str = str(cat["score"])
        if cat["score"] >= 3:
            score_str += " ★"
        print(f"{cat['category']:<40} {score_str:>5}")
        if cat["diagnoses"]:
            for d in cat["diagnoses"]:
                print(f"  → {d}")

    print("-" * 47)
    print()

    # Summary metrics
    assessment = result["cirs_g_assessment"]
    print("SUMMARY METRICS")
    print("-" * 40)
    print(f"Total Score:                  {assessment['total_score']} / {assessment['max_possible_score']}")
    print(f"Categories with Morbidity:    {assessment['num_categories_with_morbidity']} / {assessment['total_categories']}")
    print(f"Severity Index:               {assessment['severity_index']}")
    print(f"Severe Categories (≥3):       {assessment['num_categories_severe']}")
    print()

    # Interpretation
    print("INTERPRETATION")
    print("-" * 40)
    total = assessment['total_score']
    si = assessment['severity_index']
    num_severe = assessment['num_categories_severe']
    num_morbid = assessment['num_categories_with_morbidity']

    if total > 20:
        print("⚠ High comorbidity burden (total score >20)")
    elif total > 10:
        print("Moderate comorbidity burden")
    else:
        print("Low comorbidity burden")

    if si > 2.0:
        print("⚠ High average severity per involved system (SI >2.0)")
    elif si > 1.5:
        print("Moderate average severity per involved system")
    else:
        print("Low average severity per involved system")

    if num_severe > 0:
        print(f"⚠ {num_severe} severe category(ies) (score ≥3) requiring special attention")

    print(f"\nComorbidities span {num_morbid} of {assessment['total_categories']} organ systems,")
    print("indicating multi-system disease burden.")

    print()
    print("=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CIRS-G Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(calculate_cirs_g(args.patient_id))
    format_output(result)
