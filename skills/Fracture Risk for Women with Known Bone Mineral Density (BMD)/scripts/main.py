#!/usr/bin/env python3
"""
Fracture Risk for Women with Known Bone Mineral Density (BMD)
Based on Black et al. 2001 - Fracture Index with known BMD

Estimates 5-year vertebral, non-vertebral, and hip fracture risk
for postmenopausal women using clinical risk factors and BMD T-score.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime, date

from mymcp.manager import MCPManager


def parse_sql_result(result):
    """Parse the result from MCP run_read_only_sql, handling nested formats."""
    if result is None:
        return []

    # If result is a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    # Format: [{"sql_id": 0, "result": [...actual rows...]}]
    if isinstance(result, list) and len(result) > 0:
        first_item = result[0]
        if isinstance(first_item, dict):
            # Check for "result" key wrapping
            if "result" in first_item:
                inner = first_item["result"]
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, str):
                    try:
                        parsed = json.loads(inner)
                        if isinstance(parsed, list):
                            return parsed
                    except (json.JSONDecodeError, TypeError):
                        pass
            # The rows might be directly in the list
            return result

    return result if isinstance(result, list) else []


async def run_sql(manager, query):
    """Execute a SQL query and return parsed rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    return parse_sql_result(result)


async def main_async(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Get patient demographics (age, gender)
    rows = await run_sql(manager,
        f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
    )

    age = None
    gender = None
    for row in rows:
        if isinstance(row, dict):
            gender = row.get('gender')
            birth_date = row.get('birth_date')
            if birth_date:
                if isinstance(birth_date, str):
                    birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
                elif isinstance(birth_date, date):
                    pass
                else:
                    continue
                today = date.today()
                age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
            break

    # 2. Get examination reports for DXA T-score, age (fallback), and medical history
    rows = await run_sql(manager,
        f"SELECT patient_id, patient_age, patient_age_unit, exam_type, exam_item_name, "
        f"exam_findings, exam_conclusion, medical_history "
        f"FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY report_time DESC LIMIT 20"
    )

    exam_reports = [r for r in rows if isinstance(r, dict)]

    # Extract age from exam reports if not available from patient_information
    if age is None:
        for row in exam_reports:
            patient_age = row.get('patient_age')
            age_unit = row.get('patient_age_unit', '') or ''
            if patient_age and 'year' in age_unit.lower():
                age = int(patient_age)
                break

    # Extract DXA T-score and medical history text
    t_score = None
    dxa_findings = ""
    medical_history_text = ""
    for row in exam_reports:
        exam_item = row.get('exam_item_name', '') or ''
        exam_type = row.get('exam_type', '') or ''
        findings = row.get('exam_findings', '') or ''
        conclusion = row.get('exam_conclusion', '') or ''
        med_hist = row.get('medical_history', '') or ''

        # Look for DXA report
        if any(kw in (exam_item + exam_type).lower() for kw in ['dxa', 'densitometry', 'bone density']):
            dxa_findings = findings + " " + conclusion
            # Try to extract femoral neck T-score first
            t_match = re.search(r'[Ff]emoral neck [Tt]-?score[:\s]*(-?\d+\.?\d*)', dxa_findings)
            if t_match:
                t_score = float(t_match.group(1))
            else:
                # Fallback to any T-score
                t_match = re.search(r'[Tt]-?score[:\s]*(-?\d+\.?\d*)', dxa_findings)
                if t_match:
                    t_score = float(t_match.group(1))

        # Collect medical history
        if med_hist:
            medical_history_text += " " + med_hist

    # 3. Get weight from vital signs
    rows = await run_sql(manager,
        f"SELECT patient_id, weight FROM vital_signs "
        f"WHERE patient_id = '{patient_id}' AND weight IS NOT NULL "
        f"ORDER BY measure_time DESC LIMIT 5"
    )

    weight_kg = None
    for row in rows:
        if isinstance(row, dict):
            w = row.get('weight')
            if w:
                try:
                    weight_kg = float(w)
                    break
                except (ValueError, TypeError):
                    pass

    # Also check medical history for weight if not found in vital signs
    if weight_kg is None and medical_history_text:
        w_match = re.search(r'weight[:\s]*(\d+\.?\d*)\s*kg', medical_history_text, re.IGNORECASE)
        if w_match:
            weight_kg = float(w_match.group(1))
        else:
            w_match = re.search(r'(\d+\.?\d*)\s*kg', medical_history_text, re.IGNORECASE)
            if w_match:
                weight_kg = float(w_match.group(1))

    # 4. Get diagnostic records for fracture history
    rows = await run_sql(manager,
        f"SELECT patient_id, diagnosis_name FROM diagnostic_record "
        f"WHERE patient_id = '{patient_id}' AND is_valid = true "
        f"ORDER BY diagnosis_time DESC LIMIT 20"
    )

    diag_text = ""
    for row in rows:
        if isinstance(row, dict):
            diag_text += " " + (row.get('diagnosis_name', '') or '')

    # Combine all text for risk factor extraction
    all_clinical_text = medical_history_text + " " + dxa_findings + " " + diag_text
    all_clinical_text_lower = all_clinical_text.lower()

    # ============ SCORING ============

    # 1. Age score
    age_score = 0
    if age is not None:
        if age < 65:
            age_score = 0
        elif 65 <= age <= 69:
            age_score = 1
        elif 70 <= age <= 74:
            age_score = 2
        elif 75 <= age <= 79:
            age_score = 3
        elif 80 <= age <= 84:
            age_score = 4
        elif age >= 85:
            age_score = 5

    # 2. BMD T-score score
    bmd_score = 0
    if t_score is not None:
        if t_score >= -1.0:
            bmd_score = 0
        elif t_score >= -2.0:
            bmd_score = 2
        elif t_score >= -2.5:
            bmd_score = 3
        else:  # t_score < -2.5
            bmd_score = 4

    # 3. Prior fracture after age 50
    prior_fracture = 0
    if re.search(r'(prior|previous|history of|low-impact|fragility)\s*(\w+\s+)*fracture', all_clinical_text_lower):
        # Exclude explicit negative statements
        if not re.search(r'no (history of )?(prior|previous|fragility|low-impact)?\s*(\w+\s+)*fracture', all_clinical_text_lower):
            prior_fracture = 1
    elif 'distal radius fracture' in all_clinical_text_lower:
        prior_fracture = 1

    # 4. Mother had hip fracture after age 50
    maternal_hip_fracture = 0
    if re.search(r'(mother|maternal|family).*(hip|femoral|femur).*(fracture|break)', all_clinical_text_lower):
        maternal_hip_fracture = 1

    # 5. Body weight < 125 lbs (56.6 kg)
    low_weight_score = 0
    if weight_kg is not None and weight_kg < 56.6:
        low_weight_score = 1

    # 6. Active smoker
    smoker_score = 0
    if re.search(r'(smoker|smoking|tobacco|cigarette)', all_clinical_text_lower):
        # Check if non-smoker
        if re.search(r'non-smoker|non smoker|not a smoker|no (history of )?smoking|no tobacco|nonsmoker', all_clinical_text_lower):
            smoker_score = 0
        else:
            smoker_score = 1

    # 7. Requires arm assistance to stand from chair
    arm_assistance_score = 0
    if re.search(r'(arm assistance|requires arm|arms? to stand|unable to rise|difficulty rising|chair assist)', all_clinical_text_lower):
        arm_assistance_score = 2

    # ============ TOTAL SCORE & INTERPRETATION ============
    total_score = age_score + bmd_score + prior_fracture + maternal_hip_fracture + low_weight_score + smoker_score + arm_assistance_score

    if total_score < 3:
        risk_category = "Low"
        fracture_risk_5yr = "<5%"
    elif total_score <= 5:
        risk_category = "Moderate"
        fracture_risk_5yr = "5-10%"
    else:
        risk_category = "High"
        fracture_risk_5yr = ">10%"

    print()
    print("=" * 60)
    print("FRACTURE RISK ASSESSMENT (Known BMD - Black et al. 2001)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age} years -> Score: {age_score}")
    print(f"BMD T-score: {t_score} -> Score: {bmd_score}")
    print(f"Prior fracture after age 50: {'Yes' if prior_fracture else 'No'} -> Score: {prior_fracture}")
    print(f"Mother hip fracture after 50: {'Yes' if maternal_hip_fracture else 'No'} -> Score: {maternal_hip_fracture}")
    print(f"Weight < 56.6 kg (125 lbs): {'Yes' if low_weight_score else 'No'} ({weight_kg} kg) -> Score: {low_weight_score}")
    print(f"Active smoker: {'Yes' if smoker_score else 'No'} -> Score: {smoker_score}")
    print(f"Requires arm assistance: {'Yes' if arm_assistance_score else 'No'} -> Score: {arm_assistance_score}")
    print("-" * 60)
    print(f"TOTAL SCORE: {total_score}")
    print(f"5-Year Fracture Risk: {fracture_risk_5yr}")
    print(f"Risk Category: {risk_category}")
    print("=" * 60)

    await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='Fracture Risk for Women with Known Bone Mineral Density (BMD) Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='The unique patient identifier in the EHR database'
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
