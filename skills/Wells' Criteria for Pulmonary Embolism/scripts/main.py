#!/usr/bin/env python3
"""
Wells' Criteria for Pulmonary Embolism Calculator

The Wells' Criteria is a clinical prediction rule used to estimate the
pretest probability of pulmonary embolism (PE) in patients presenting
with symptoms suggestive of PE.

Wells' Criteria (7 items):
1. Previously diagnosed DVT or PE                      -> 1.5 points
2. Heart rate >= 100 bpm                                -> 1.5 points
3. Surgery or immobilization within the past 30 days    -> 1.5 points
4. Hemoptysis                                           -> 1.0 points
5. Active malignancy (treatment within 6 mo or palliative) -> 1.0 points
6. Clinical signs/symptoms of DVT                       -> 3.0 points
7. PE is most likely diagnosis (or equally likely)      -> 3.0 points

Interpretation:
- Score <= 4: PE Unlikely (consider D-dimer)
- Score > 4: PE Likely (proceed to imaging, e.g., CTPA)
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_query_result(raw_result) -> list:
    """Parse the raw query result into a list of row dicts."""
    parsed = None
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_result, list):
        parsed = raw_result
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        return []

    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and "result" in first_item:
            result_val = first_item["result"]
            if isinstance(result_val, list):
                return result_val
            return []
        return parsed

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient data relevant to Wells' Criteria."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.gender, pi.birth_date,
                   EXTRACT(YEAR FROM age(CURRENT_DATE, pi.birth_date)) as age
            FROM patient_information pi
            WHERE pi.patient_id = '{patient_id}';
            """
        }
    )
    demographics = parse_query_result(demo_result)

    # Query vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT vs.heart_rate, vs.pulse, vs.systolic_pressure, vs.diastolic_pressure,
                   vs.temperature, vs.breathe, vs.height, vs.weight
            FROM vital_signs vs
            WHERE vs.patient_id = '{patient_id}'
            ORDER BY vs.measure_time DESC
            LIMIT 1;
            """
        }
    )
    vital_signs = parse_query_result(vs_result)

    # Query admission record
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT ar.chief_complaints, ar.present_illness, ar.past_medical_history,
                   ar.personal_history, ar.physical_examination, ar.admission_diagnosis,
                   ar.initial_diagnosis
            FROM admission_record ar
            WHERE ar.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )
    admission = parse_query_result(admit_result)

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT dr.diagnosis_name, dr.diagnosis_class_name, dr.main_flag
            FROM diagnostic_record dr
            WHERE dr.patient_id = '{patient_id}'
            ORDER BY dr.diagnosis_time DESC
            LIMIT 20;
            """
        }
    )
    diagnostics = parse_query_result(diag_result)

    # Query anesthesia record for recent surgery
    anes_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT ar.*
            FROM anethesia_record ar
            WHERE ar.patient_id = '{patient_id}'
            LIMIT 5;
            """
        }
    )
    anesthesia = parse_query_result(anes_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "vital_signs": vital_signs,
        "admission": admission,
        "diagnostics": diagnostics,
        "anesthesia": anesthesia
    }


def evaluate_wells_criteria(data: dict) -> dict:
    """
    Evaluate each Wells' criterion based on the patient data.

    Returns a dictionary with each criterion, whether it's met, its point value,
    and the overall result.
    """
    criteria = {}

    # ---- Parse vital signs ----
    vs_rows = data.get("vital_signs", [])
    heart_rate = None
    if vs_rows and len(vs_rows) > 0:
        hr_val = vs_rows[0].get("heart_rate")
        if hr_val is not None:
            try:
                heart_rate = int(float(hr_val))
            except (ValueError, TypeError):
                # Try extracting numeric portion from strings like "98 /min"
                hr_match = re.match(r'([\d.]+)', str(hr_val).strip())
                if hr_match:
                    heart_rate = int(float(hr_match.group(1)))
                else:
                    heart_rate = None

    # ---- Parse admission record ----
    admit_rows = data.get("admission", [])
    present_illness = ""
    past_medical_history = ""
    physical_examination = ""
    personal_history = ""
    chief_complaints = ""
    admission_diagnosis = ""
    initial_diagnosis = ""
    if admit_rows and len(admit_rows) > 0:
        present_illness = admit_rows[0].get("present_illness", "") or ""
        past_medical_history = admit_rows[0].get("past_medical_history", "") or ""
        physical_examination = admit_rows[0].get("physical_examination", "") or ""
        personal_history = admit_rows[0].get("personal_history", "") or ""
        chief_complaints = admit_rows[0].get("chief_complaints", "") or ""
        admission_diagnosis = admit_rows[0].get("admission_diagnosis", "") or ""
        initial_diagnosis = admit_rows[0].get("initial_diagnosis", "") or ""

    # Combine all text fields for keyword searching
    all_text = f"{chief_complaints} {present_illness} {past_medical_history} {physical_examination} {personal_history}".lower()
    diagnosis_text = f"{admission_diagnosis} {initial_diagnosis}".lower()

    # ---- Parse diagnostic records ----
    diag_rows = data.get("diagnostics", [])
    diag_names = [d.get("diagnosis_name", "").lower() for d in diag_rows if d.get("diagnosis_name")]

    # ---- Parse anesthesia records ----
    anes_rows = data.get("anesthesia", [])
    has_recent_surgery_anes = len(anes_rows) > 0

    # ===== WELLS' CRITERIA EVALUATION =====

    # ---- Criterion 1: Previously diagnosed DVT or PE (1.5 points) ----
    prior_vte = False
    # Check text for prior VTE history
    if re.search(r'(prior|previous|history\s+of)\s*(pe|pulmonary\s+embol|dvt|deep\s+vein|vte|venous\s+thromboembol|blood\s+clot|thromboembol)', all_text):
        prior_vte = True
    # Check diagnostic records for previous DVT/PE (not current admission)
    for dn in diag_names:
        if re.search(r'(prior|previous|history|chronic|recurrent).*(dvt|deep\s+vein|pulmonary\s+embol|pe|thromboembol)', dn):
            prior_vte = True
    # Check for explicit denial
    if re.search(r'(no|denies|deny|without)\s+([\w,;]+\s+){0,8}(prior\s+|previous\s+|history\s+of\s+)?(pe|dvt|vte|venous\s+thromboembol|blood\s+clot|thromboembol)', all_text):
        prior_vte = False

    criteria["previous_dvt_or_pe"] = {
        "description": "Previously diagnosed DVT or PE",
        "points": 1.5,
        "met": prior_vte,
        "evidence": "Prior VTE found in history" if prior_vte else "No prior VTE identified"
    }

    # ---- Criterion 2: Heart rate >= 100 bpm (1.5 points) ----
    tachycardic = heart_rate is not None and heart_rate >= 100

    criteria["heart_rate_ge_100"] = {
        "description": "Heart rate >= 100 bpm",
        "points": 1.5,
        "met": tachycardic,
        "evidence": f"Heart rate: {heart_rate} bpm" if heart_rate else "Heart rate not available"
    }

    # ---- Criterion 3: Surgery or immobilization within 30 days (1.5 points) ----
    # Check for surgery and immobilization separately, then combine
    has_surgery = False
    has_immobilization = False

    # Check anesthesia records for recent surgery
    if has_recent_surgery_anes:
        has_surgery = True
    # Check text for surgery
    if re.search(r'surgery|operation|postoperative|post-operative|post\s+op', all_text):
        has_surgery = True
    # Check text for immobilization (cast, limited mobility, bed rest, etc.)
    immob_match = re.search(r'immobili[sz]ation|cast|bed\s+bound|bed\s+rest|limited\s+mobil|non-?ambulatory|non-?weight\s+bearing', all_text)
    if immob_match:
        has_immobilization = True

    # Check for surgery denial (e.g., "No recent surgery under general anesthesia")
    surgery_denied = False
    if re.search(r'(no|denies|deny|without)\s+([\w,;]+\s+){0,8}(recent\s+)?(surgery|operation)', all_text):
        surgery_denied = True
    # Check for immobilization denial - but NOT partial denials like "no other immobilization"
    # Only match clear denials of immobilization itself
    immobilization_denied = False
    if re.search(r'(no|denies|deny|without)\s+(recent\s+)?(immobili[sz]ation)', all_text):
        immobilization_denied = True
    # Also check "no history of immobilization" pattern
    if re.search(r'(no|denies|deny|without)\s+(history\s+of\s+)?(immobili[sz]ation)', all_text):
        immobilization_denied = True

    # Apply denials only to their respective categories
    # But if there is strong positive evidence (cast, bed rest, etc.), don't override with a weak denial
    if surgery_denied:
        has_surgery = False
    strong_immob_evidence = bool(re.search(r'cast|bed\s+bound|bed\s+rest', all_text))
    if immobilization_denied and not strong_immob_evidence:
        has_immobilization = False

    # Combine: criterion is met if either surgery OR immobilization is present
    surgery_immobilization = has_surgery or has_immobilization

    evidence_parts = []
    if has_surgery:
        evidence_parts.append("Recent surgery identified")
    if has_immobilization:
        evidence_parts.append("Immobilization identified (cast/limited mobility)")
    if not surgery_immobilization:
        evidence_parts.append("No recent surgery/immobilization")

    criteria["surgery_or_immobilization"] = {
        "description": "Surgery or immobilization within the past 30 days",
        "points": 1.5,
        "met": surgery_immobilization,
        "evidence": "; ".join(evidence_parts)
    }

    # ---- Criterion 4: Hemoptysis (1.0 points) ----
    hemoptysis_present = False
    if re.search(r'hemoptysis|coughing\s+up\s+blood|blood\s+in\s+sputum|bloody\s+sputum', all_text):
        hemoptysis_present = True
    # Check for denial
    if re.search(r'(denies|deny|no|without)\s+([\w,;]+\s+){0,5}hemoptysis', all_text):
        hemoptysis_present = False
    if re.search(r'(denies|deny|no|without)\s+([\w,;]+\s+){0,5}(coughing\s+up\s+blood|blood\s+in\s+sputum|bloody\s+sputum)', all_text):
        hemoptysis_present = False

    criteria["hemoptysis"] = {
        "description": "Hemoptysis",
        "points": 1.0,
        "met": hemoptysis_present,
        "evidence": "Hemoptysis present" if hemoptysis_present else "No hemoptysis"
    }

    # ---- Criterion 5: Active malignancy (1.0 points) ----
    active_malignancy = False
    # Check text for malignancy/cancer
    if re.search(r'(active\s+)?(cancer|malignan|carcinoma|chemo|radiation\s+therapy|tumor|oncolog|metasta)', all_text):
        active_malignancy = True
    # Check diagnostic records for malignancy
    for dn in diag_names:
        if re.search(r'(cancer|malignan|carcinoma|tumor|neoplasm|adenocarcinoma|lymphoma|leukemia|melanoma|sarcoma)', dn):
            active_malignancy = True
    # Check for denial or history of treated/remitted cancer
    if re.search(r'(no|denies|deny|without)\s+([\w,;]+\s+){0,15}(cancer|malignan|tumor|neoplasm)', all_text):
        active_malignancy = False
    # Check for remission/treated cancer (not active)
    if re.search(r'(remission|cured|resected|no\s+evidence\s+of\s+disease|ned|history\s+of\s+\w+\s+cancer)', all_text):
        active_malignancy = False

    criteria["active_malignancy"] = {
        "description": "Active malignancy (treatment within 6 months or palliative)",
        "points": 1.0,
        "met": active_malignancy,
        "evidence": "Active malignancy identified" if active_malignancy else "No active malignancy"
    }

    # ---- Criterion 6: Clinical signs/symptoms of DVT (3.0 points) ----
    dvt_signs = False
    # Check for DVT clinical signs
    if re.search(r'unilateral.*?(leg|calf|lower\s+extremit|limb)', all_text):
        dvt_signs = True
    elif re.search(r'(left|right)\s*(calf|leg|lower\s+extremit|limb).{0,30}(swell|edema|pain|tenderness)', all_text):
        dvt_signs = True
    elif re.search(r'(calf|leg|lower\s+extremit).{0,30}(swell|edema|pain|tenderness)', all_text):
        dvt_signs = True
    elif re.search(r'(swell|edema).{0,30}(calf|leg|lower\s+extremit|limb)', all_text):
        dvt_signs = True
    elif re.search(r'pitting\s+edema', all_text):
        dvt_signs = True
    elif re.search(r'calf\s+(pain|tenderness|swelling)', all_text):
        dvt_signs = True
    elif re.search(r'positive\s+homans', all_text):
        dvt_signs = True
    # Check for denial
    if re.search(r'(no|denies|deny|without)\s+.{0,50}(leg|calf|lower\s+extremit).{0,30}(swell|edema|pain|tenderness)', all_text):
        dvt_signs = False
    if re.search(r'(no|denies|deny|without)\s+.{0,30}(swell|edema|pain|tenderness).{0,50}(leg|calf|lower\s+extremit)', all_text):
        dvt_signs = False
    if re.search(r'(no|denies|deny|without)\s+unilateral.{0,50}(leg|calf|lower\s+extremit|limb)', all_text):
        dvt_signs = False
    # Specific pattern: "no leg swelling" or "no unilateral leg swelling"
    if re.search(r'no\s+(unilateral\s+)?(leg|calf)\s+(swell|edema|pain|tenderness)', all_text):
        dvt_signs = False

    criteria["clinical_signs_of_dvt"] = {
        "description": "Clinical signs/symptoms of DVT (leg swelling, pain with palpation)",
        "points": 3.0,
        "met": dvt_signs,
        "evidence": "Clinical DVT signs present" if dvt_signs else "No clinical DVT signs"
    }

    # ---- Criterion 7: PE is most likely diagnosis (3.0 points) ----
    pe_most_likely = False
    # Check if admission/initial diagnosis specifically identifies PE
    if re.search(r'(pulmonary\s+embol|pe\\b|embol)', diagnosis_text):
        pe_most_likely = True
    # Also check the combined text for explicit statements about PE being most likely
    if re.search(r'(pe|pulmonary\s+embol).{0,30}(most\s+likely|likely\s+diagnosis|primary\s+diagnosis|working\s+diagnosis)', all_text):
        pe_most_likely = True
    if re.search(r'(most\s+likely|likely\s+diagnosis).{0,30}(pe|pulmonary\s+embol)', all_text):
        pe_most_likely = True
    # Check if PE is explicitly denied as most likely
    if re.search(r'(pe|pulmonary\s+embol).{0,30}(unlikely|less\s+likely|not\s+likely|ruled\s+out|excluded)', all_text):
        pe_most_likely = False

    criteria["pe_most_likely_diagnosis"] = {
        "description": "PE is most likely diagnosis (or equally likely)",
        "points": 3.0,
        "met": pe_most_likely,
        "evidence": "PE identified as primary/most likely diagnosis" if pe_most_likely else "PE not identified as most likely diagnosis"
    }

    return criteria


async def calculate_wells(patient_id: str) -> dict:
    """
    Main function to calculate Wells' Criteria for a given patient.

    Args:
        patient_id: The patient identifier in the EHR system.

    Returns:
        Dictionary with Wells' criteria, score, and interpretation.
    """
    # Get patient data from EHR
    data = await get_patient_data(patient_id)

    # Evaluate Wells' criteria
    criteria = evaluate_wells_criteria(data)

    # Calculate score
    score = sum(c["points"] for c in criteria.values() if c["met"])

    # Determine probability category
    pe_likely = score > 4
    if pe_likely:
        interpretation = (
            f"Wells' Score = {score:.1f} (> 4 points): PE LIKELY. "
            "The pretest probability of PE is high. "
            "Proceed directly to diagnostic imaging (CT pulmonary angiography or V/Q scan). "
            "D-dimer alone is insufficient to rule out PE at this probability level."
        )
    else:
        interpretation = (
            f"Wells' Score = {score:.1f} (<= 4 points): PE UNLIKELY. "
            "The pretest probability of PE is low to moderate. "
            "Consider D-dimer testing; if D-dimer is negative, PE can be reasonably excluded "
            "without imaging. If D-dimer is positive, proceed to CTPA or V/Q scan."
        )

    return {
        "patient_id": patient_id,
        "criteria": criteria,
        "score": score,
        "pe_likely": pe_likely,
        "interpretation": interpretation
    }


def main():
    parser = argparse.ArgumentParser(
        description="Wells' Criteria for Pulmonary Embolism Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_wells(args.patient_id))

    print("=" * 60)
    print("Wells' Criteria for Pulmonary Embolism")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print()
    print("Criteria Evaluation:")
    print("-" * 40)
    for key, c in result["criteria"].items():
        status = "POSITIVE" if c["met"] else "Negative"
        print(f"  {c['description']}: {status} ({c['points']} pts) - {c['evidence']}")
    print()
    print(f"Wells' Score: {result['score']:.1f} points")
    print(f"Category: {'PE Likely' if result['pe_likely'] else 'PE Unlikely'}")
    print()
    print("Interpretation:")
    print(result["interpretation"])


if __name__ == "__main__":
    main()
