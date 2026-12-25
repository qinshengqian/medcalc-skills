#!/usr/bin/env python3
"""
PFO-Associated Stroke Causal Likelihood (PASCAL) Classification System

Assesses stroke causality due to patent foramen ovale (PFO) by combining
RoPE Score and high-risk PFO features (large shunt size and/or atrial septal aneurysm).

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


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP and return rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql},
    )
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    # Handle MCP result format: [{"sql_id": N, "result": [rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        # Already a list of row dicts
        return parsed
    if isinstance(parsed, dict):
        if "result" in parsed:
            return parsed["result"]
    return []


async def gather_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query EHR for all relevant patient data in separate calls."""

    # 1. Demographics from patient_information
    rows = await query_sql(
        manager,
        f"SELECT gender, patient_name FROM patient_information WHERE patient_id = '{patient_id}' LIMIT 1"
    )
    patient = rows[0] if rows else {}

    # 2. Diagnoses
    rows = await query_sql(
        manager,
        f"SELECT diagnosis_name, diagnosis_code, main_flag FROM diagnostic_record WHERE patient_id = '{patient_id}'"
    )
    diagnoses = rows if rows else []

    # 3. Examination reports (echo / bubble study)
    rows = await query_sql(
        manager,
        f"""SELECT exam_item_name, exam_findings, exam_conclusion,
                  intact_exam_report, medical_history, patient_age
           FROM examination_report WHERE patient_id = '{patient_id}'"""
    )
    exams = rows if rows else []

    # 4. Admission records
    rows = await query_sql(
        manager,
        f"""SELECT past_medical_history, present_illness, document_content,
                  personal_history, supplementary_diagnosis
           FROM admission_record WHERE patient_id = '{patient_id}'"""
    )
    admissions = rows if rows else []

    # 5. Visit info for age
    rows = await query_sql(
        manager,
        f"SELECT patient_age, gender FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1"
    )
    visit = rows[0] if rows else {}

    # Determine age
    age = visit.get('patient_age')
    if age is None:
        for e in exams:
            if e.get('patient_age') is not None:
                age = e['patient_age']
                break

    gender = patient.get('gender') or visit.get('gender') or ''

    return {
        'patient': {'gender': gender},
        'age': age,
        'diagnoses': diagnoses,
        'exams': exams,
        'admissions': admissions,
    }


def compute_rope_score(data: dict) -> dict:
    """
    Compute the RoPE (Risk of Paradoxical Embolism) Score.

    RoPE Score components (max 10):
      Age 18-29: 1 | 30-39: 2 | 40-49: 3 | 50-59: 4 | 60-69: 5 | >=70: 0
      No hypertension: +1
      No diabetes: +1
      Non-smoker: +1
      No prior stroke/TIA: +1
      Cortical stroke on imaging: +1
    """
    age = data.get('age')
    diagnoses = data.get('diagnoses') or []
    exams = data.get('exams') or []
    admissions = data.get('admissions') or []

    # ── Age scoring (stratified) ────────────────────────────────────────
    if age is not None:
        if 18 <= age <= 29:
            age_pts = 1
        elif 30 <= age <= 39:
            age_pts = 2
        elif 40 <= age <= 49:
            age_pts = 3
        elif 50 <= age <= 59:
            age_pts = 4
        elif 60 <= age <= 69:
            age_pts = 5
        else:
            age_pts = 0
    else:
        age_pts = 0

    # ── Combine all free-text ───────────────────────────────────────────
    text_parts = []
    for d in diagnoses:
        text_parts.append(d.get('diagnosis_name') or '')
        text_parts.append(d.get('diagnosis_code') or '')
    for e in exams:
        text_parts.append(e.get('exam_findings') or '')
        text_parts.append(e.get('exam_conclusion') or '')
        text_parts.append(e.get('intact_exam_report') or '')
        text_parts.append(e.get('medical_history') or '')
    for adm in admissions:
        text_parts.append(adm.get('past_medical_history') or '')
        text_parts.append(adm.get('present_illness') or '')
        text_parts.append(adm.get('document_content') or '')
        text_parts.append(adm.get('personal_history') or '')
        text_parts.append(adm.get('supplementary_diagnosis') or '')
    all_text = ' '.join(text_parts).lower()

    # No hypertension → +1
    has_htn = bool(re.search(r'hypertension|htn|\bi10\b|\bi11\b|\bi12\b|\bi13\b|\bi15\b', all_text))
    htn_pts = 0 if has_htn else 1

    # No diabetes → +1
    has_dm = bool(re.search(r'diabetes|t2dm|type.?2|e11\.|diabetic', all_text))
    dm_pts = 0 if has_dm else 1

    # Non-smoker → +1
    nonsmoker = bool(re.search(r'nonsmok|non.?smok|never smok', all_text))
    active_smoker = bool(re.search(r'current smoker|active smoker', all_text))
    any_smoke = bool(re.search(r'smok|tobacco|cigarette', all_text))
    is_smoker = active_smoker or (any_smoke and not nonsmoker)
    smoke_pts = 0 if is_smoker else 1

    # No prior stroke/TIA → +1
    has_prior = bool(re.search(
        r'prior stroke|previous stroke|prior tia|previous tia'
        r'|history of stroke|history of tia|recurrent stroke',
        all_text
    ))
    prior_pts = 0 if has_prior else 1

    # Cortical stroke on imaging → +1
    cortical = bool(re.search(r'cortical', all_text))
    cortical_pts = 1 if cortical else 0

    total = age_pts + htn_pts + dm_pts + smoke_pts + prior_pts + cortical_pts

    return {
        'age': age,
        'age_points': age_pts,
        'has_hypertension': has_htn,
        'no_htn_points': htn_pts,
        'has_diabetes': has_dm,
        'no_dm_points': dm_pts,
        'is_smoker': is_smoker,
        'non_smoker_points': smoke_pts,
        'has_prior_stroke_tia': has_prior,
        'no_prior_points': prior_pts,
        'cortical_stroke': cortical,
        'cortical_points': cortical_pts,
        'total_rope_score': total,
        'rope_ge_7': total >= 7,
    }


def assess_high_risk_pfo(data: dict) -> dict:
    """
    Assess whether high-risk PFO features are present.

    High-risk PFO features:
    - Large shunt size (moderate/large right-to-left shunt on bubble study)
    - Atrial septal aneurysm (ASA)
    """
    exams = data.get('exams') or []
    diagnoses = data.get('diagnoses') or []
    admissions = data.get('admissions') or []

    # Combine relevant text
    text_parts = []
    for e in exams:
        text_parts.append(e.get('exam_findings') or '')
        text_parts.append(e.get('exam_conclusion') or '')
        text_parts.append(e.get('intact_exam_report') or '')
    for d in diagnoses:
        text_parts.append(d.get('diagnosis_name') or '')
    for adm in admissions:
        text_parts.append(adm.get('document_content') or '')
        text_parts.append(adm.get('supplementary_diagnosis') or '')
    all_text = ' '.join(text_parts).lower()

    # Large shunt indicators
    has_large_shunt = bool(re.search(
        r'large shunt|moderate.*shunt|significant shunt|massive shunt|shower|curtain'
        r'|large right-to-left|large r.l',
        all_text
    ))

    # Small shunt explicitly noted
    has_small_shunt = bool(re.search(r'small.*(shunt|pfo)', all_text))
    if has_small_shunt and not has_large_shunt:
        has_large_shunt = False  # small explicitly overrides

    # Atrial septal aneurysm
    no_asa = bool(re.search(r'no atrial septal aneurysm|without.*asa|no asa|without atrial septal aneurysm', all_text))
    has_asa = False
    if not no_asa:
        has_asa = bool(re.search(r'atrial septal aneurysm|\basa\b', all_text))

    high_risk = has_large_shunt or has_asa

    return {
        'has_large_shunt': has_large_shunt,
        'has_small_shunt': has_small_shunt,
        'has_atrial_septal_aneurysm': has_asa,
        'high_risk_pfo': high_risk,
    }


def classify_pascal(rope_ge_7: bool, high_risk_pfo: bool) -> str:
    """
    Apply the PASCAL Classification System.

    | RoPE Score | High-Risk PFO | PASCAL Classification |
    |------------|---------------|----------------------|
    | >=7        | Yes           | Probable             |
    | >=7        | No            | Possible             |
    | <7         | Yes           | Possible             |
    | <7         | No            | Unlikely             |
    """
    if rope_ge_7 and high_risk_pfo:
        return 'Probable'
    elif rope_ge_7 or high_risk_pfo:
        return 'Possible'
    else:
        return 'Unlikely'


async def main(patient_id: str):
    """Main function to compute PASCAL classification for a patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Gather patient data
        data = await gather_patient_data(manager, patient_id)

        if not data.get('age') and not data.get('diagnoses') and not data.get('exams'):
            print(f"ERROR: No data found for patient_id: {patient_id}")
            return

        # Step 2: Compute RoPE Score
        rope = compute_rope_score(data)

        # Step 3: Assess high-risk PFO features
        pfo = assess_high_risk_pfo(data)

        # Step 4: Apply PASCAL Classification
        pascal = classify_pascal(rope['rope_ge_7'], pfo['high_risk_pfo'])

        # Step 5: Output
        print("=" * 70)
        print("PFO-Associated Stroke Causal Likelihood (PASCAL) Classification")
        print("=" * 70)
        print()
        print("--- RoPE Score Components ---")
        print(f"  Age: {rope.get('age', 'N/A')} → Age points: {rope['age_points']}")
        print(f"  No hypertension: {'Yes' if rope['no_htn_points'] else 'No'} (has HTN: {'Yes' if rope['has_hypertension'] else 'No'})")
        print(f"  No diabetes: {'Yes' if rope['no_dm_points'] else 'No'} (has DM: {'Yes' if rope['has_diabetes'] else 'No'})")
        print(f"  Non-smoker: {'Yes' if rope['non_smoker_points'] else 'No'} (smoker: {'Yes' if rope['is_smoker'] else 'No'})")
        print(f"  No prior stroke/TIA: {'Yes' if rope['no_prior_points'] else 'No'} (has prior: {'Yes' if rope['has_prior_stroke_tia'] else 'No'})")
        print(f"  Cortical stroke: {'Yes' if rope['cortical_points'] else 'No'}")
        print(f"  RoPE Total: {rope['total_rope_score']} (≥7: {'Yes' if rope['rope_ge_7'] else 'No'})")
        print()
        print("--- High-Risk PFO Features ---")
        print(f"  Large shunt: {'Yes' if pfo['has_large_shunt'] else 'No'}")
        print(f"  Small shunt: {'Yes' if pfo['has_small_shunt'] else 'No'}")
        print(f"  Atrial septal aneurysm: {'Yes' if pfo['has_atrial_septal_aneurysm'] else 'No'}")
        print(f"  High-risk PFO: {'Yes' if pfo['high_risk_pfo'] else 'No'}")
        print()
        print("--- PASCAL Classification ---")
        print(f"  Classification: {pascal}")
        print()
        print("--- Interpretation ---")
        if pascal == 'Probable':
            print("  Strong likelihood that the PFO caused the stroke.")
            print("  PFO closure for secondary prevention is strongly considered.")
        elif pascal == 'Possible':
            print("  Moderate likelihood that the PFO caused the stroke.")
            print("  PFO closure may be considered; shared decision-making recommended.")
        else:
            print("  Low likelihood that the PFO caused the stroke.")
            print("  Focus on alternative etiologies and guideline-directed management;")
            print("  PFO closure may not be beneficial.")
        print()
        if pascal == 'Unlikely':
            print("--- Clinical Context ---")
            print("  The PFO is likely an incidental finding.")
            print("  Alternative stroke mechanisms (e.g., atrial fibrillation, large artery")
            print("  atherosclerosis, small vessel disease) should be pursued as the")
            print("  primary etiology. Anticoagulation for AF is the priority.")
        print("=" * 70)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="PFO-Associated Stroke Causal Likelihood (PASCAL) Classification System"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))