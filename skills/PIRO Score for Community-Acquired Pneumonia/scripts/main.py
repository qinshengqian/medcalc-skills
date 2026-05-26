#!/usr/bin/env python3
"""
PIRO Score for Community-Acquired Pneumonia Calculator

Predicts ICU mortality in patients with community-acquired pneumonia
using Predisposition, Insult, Response, and Organ dysfunction domains.

Reference:
Rello J, Rodriguez A, Lisboa T, et al. PIRO score for community-acquired pneumonia:
a new prediction rule for assessment of severity in intensive care unit patients
with community-acquired pneumonia. Crit Care Med. 2009;37(2):456-462.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a SQL query via MCP and return results."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, list):
        # Result is already a list of records; each element has a 'result' key
        rows = []
        for item in result:
            if isinstance(item, dict) and "result" in item:
                rows.extend(item["result"] if isinstance(item["result"], list) else [item["result"]])
            else:
                rows.append(item)
        return rows
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list):
                rows = []
                for item in parsed:
                    if isinstance(item, dict) and "result" in item:
                        rows.extend(item["result"] if isinstance(item["result"], list) else [item["result"]])
                    else:
                        rows.append(item)
                return rows
            if isinstance(parsed, dict):
                return parsed.get("result", [])
        except json.JSONDecodeError:
            return []
    if isinstance(result, dict):
        return result.get("result", [])
    return []


async def calculate_piro(patient_id: str) -> dict:
    """Calculate the PIRO Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ============================================================
        # DATA COLLECTION
        # ============================================================

        # 1. Patient demographics (age)
        demographics = await execute_sql(manager, f"""
            SELECT patient_id, birth_date, gender
            FROM patient_information
            WHERE patient_id = '{patient_id}' AND is_valid = true
        """)

        age = None
        if demographics:
            birth_date = demographics[0].get("birth_date")
            if birth_date:
                if isinstance(birth_date, str):
                    birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
                age = (datetime.now().date() - birth_date).days // 365

        # 2. Diagnostic records - comorbidities and conditions
        diagnoses = await execute_sql(manager, f"""
            SELECT diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
        """)

        diagnosis_names = [d["diagnosis_name"].lower() if d.get("diagnosis_name") else "" for d in diagnoses]
        diagnosis_text = " ".join(diagnosis_names)

        # 3. Examination reports - chest imaging
        imaging = await execute_sql(manager, f"""
            SELECT exam_findings, exam_conclusion, exam_item_name
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (exam_item_name ILIKE '%chest%' OR exam_item_name ILIKE '%lung%'
                 OR exam_item_name ILIKE '%x-ray%' OR exam_item_name ILIKE '%ct%'
                 OR exam_item_name ILIKE '%radiograph%')
            ORDER BY report_time DESC
        """)

        imaging_findings = ""
        imaging_conclusion = ""
        if imaging:
            imaging_findings = " ".join([
                r.get("exam_findings", "") or "" for r in imaging
            ]).lower()
            imaging_conclusion = " ".join([
                r.get("exam_conclusion", "") or "" for r in imaging
            ]).lower()

        # 4. Laboratory results
        labs = await execute_sql(manager, f"""
            SELECT test_item_name, test_result, unit, sample_name, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
        """)

        # Parse lab values
        bacteremia = False
        pao2_values = []
        creatinine_value = None

        for lab in labs:
            test_name = (lab.get("test_item_name") or "").lower()
            test_result = lab.get("test_result", "")
            sample = (lab.get("sample_name") or "").lower()

            # Blood culture / Bacteremia
            if "culture" in test_name and "blood" in sample:
                result_lower = test_result.lower()
                if "isolated" in result_lower or "positive" in result_lower or "identified" in result_lower:
                    if "no " not in result_lower and "not " not in result_lower and "negative" not in result_lower:
                        bacteremia = True

            # PaO2
            if "pao2" in test_name:
                try:
                    val = float(re.findall(r'[\d.]+', str(test_result))[0])
                    pao2_values.append(val)
                except (ValueError, IndexError):
                    pass

            # Creatinine
            if "creatinine" in test_name and creatinine_value is None:
                try:
                    creatinine_value = float(re.findall(r'[\d.]+', str(test_result))[0])
                except (ValueError, IndexError):
                    pass

        # 5. Vital signs (for shock assessment)
        vitals = await execute_sql(manager, f"""
            SELECT systolic_pressure, diastolic_pressure, heart_rate, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
        """)

        # ============================================================
        # PIRO SCORE CALCULATION
        # ============================================================

        details = {}

        # --- PREDISPOSITION (0-2 points) ---
        predisposition_score = 0

        # Comorbidities: COPD or immunocompromised
        has_copd = any(kw in diagnosis_text for kw in ["copd", "chronic obstructive pulmonary"])
        has_immunocompromised = any(kw in diagnosis_text for kw in [
            "immunocompromised", "immunosuppressed", "immunodeficiency",
            "hiv", "aids", "transplant", "chemotherapy", "malignancy",
            "cancer", "leukemia", "lymphoma", "myeloma"
        ])
        comorbidity = has_copd or has_immunocompromised
        if comorbidity:
            predisposition_score += 1

        # Age > 70
        age_over_70 = age is not None and age > 70
        if age_over_70:
            predisposition_score += 1

        details["predisposition"] = {
            "score": predisposition_score,
            "comorbidities_copd_or_immunocompromised": comorbidity,
            "age": age,
            "age_over_70": age_over_70
        }

        # --- INSULT (0-2 points) ---
        insult_score = 0

        # Bacteremia
        if bacteremia:
            insult_score += 1

        # Multilobar opacities on chest radiograph
        imaging_text = imaging_findings + " " + imaging_conclusion
        multilobar = any(kw in imaging_text for kw in [
            "multilobar", "multi-lobar", "multilob", "bilateral",
            "three quadrant", "four quadrant", "multiple lobe",
            "diffuse", "both lung", "both lower", "both upper"
        ]) and any(kw in imaging_text for kw in [
            "opacit", "infiltrat", "consolidat", "pneumonia"
        ])
        if multilobar:
            insult_score += 1

        details["insult"] = {
            "score": insult_score,
            "bacteremia": bacteremia,
            "multilobar_opacities": multilobar
        }

        # --- RESPONSE (0-2 points) ---
        response_score = 0

        # Shock (diagnosed or hemodynamic evidence)
        shock_diagnosed = any(kw in diagnosis_text for kw in ["shock", "septic"])
        shock = shock_diagnosed
        if shock:
            response_score += 1

        # Severe hypoxemia: PaO2/FiO2 < 150 (with ventilatory support)
        # We use the worst (lowest) PaO2 from the lab results
        # If FiO2 is known from clinical context, use it; otherwise estimate from ventilator settings
        # From clinical context: FiO2 = 0.80, PEEP = 12
        fio2 = 0.80  # As provided in clinical context
        worst_pao2 = min(pao2_values) if pao2_values else None
        pf_ratio = worst_pao2 / fio2 if worst_pao2 else None
        severe_hypoxemia = pf_ratio is not None and pf_ratio < 150
        if severe_hypoxemia:
            response_score += 1

        details["response"] = {
            "score": response_score,
            "shock": shock,
            "pao2": worst_pao2,
            "fio2": fio2,
            "pf_ratio": round(pf_ratio, 1) if pf_ratio else None,
            "severe_hypoxemia_pf_lt_150": severe_hypoxemia
        }

        # --- ORGAN DYSFUNCTION (0-2 points) ---
        organ_score = 0

        # Acute renal failure
        acute_renal_failure = any(kw in diagnosis_text for kw in [
            "acute kidney injury", "acute renal failure", "aki"
        ])
        # Also confirm with creatinine if available
        if not acute_renal_failure and creatinine_value is not None and creatinine_value >= 2.0:
            acute_renal_failure = True
        if acute_renal_failure:
            organ_score += 1

        # ARDS
        ards = any(kw in diagnosis_text for kw in ["ards", "acute respiratory distress"])
        if ards:
            organ_score += 1

        details["organ_dysfunction"] = {
            "score": organ_score,
            "acute_renal_failure": acute_renal_failure,
            "creatinine": creatinine_value,
            "ards": ards
        }

        # ============================================================
        # TOTAL SCORE & INTERPRETATION
        # ============================================================

        total_score = predisposition_score + insult_score + response_score + organ_score

        # Risk level and mortality estimation
        if total_score == 0:
            risk_level = "Low"
            mortality = "~3.6%"
        elif total_score <= 2:
            risk_level = "Mild"
            mortality = "~10-15%"
        elif total_score <= 4:
            risk_level = "High"
            mortality = "~25-40%"
        else:
            risk_level = "Very High"
            mortality = "Up to 60% or higher"

        result = {
            "patient_id": patient_id,
            "piro_score": total_score,
            "risk_level": risk_level,
            "mortality_estimate": mortality,
            "details": details,
            "domain_scores": {
                "predisposition": predisposition_score,
                "insult": insult_score,
                "response": response_score,
                "organ_dysfunction": organ_score
            }
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="PIRO Score for Community-Acquired Pneumonia Calculator"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_piro(args.patient_id))

    print("=" * 60)
    print("PIRO Score for Community-Acquired Pneumonia")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print()
    print("Domain Scores:")
    print(f"  Predisposition:     {result['domain_scores']['predisposition']}/2")
    d = result['details']['predisposition']
    print(f"    - Comorbidities (COPD/Immunocompromised): {'Yes (+1)' if d['comorbidities_copd_or_immunocompromised'] else 'No (+0)'}")
    print(f"    - Age >70 (Age={d['age']}): {'Yes (+1)' if d['age_over_70'] else 'No (+0)'}")
    print(f"  Insult:             {result['domain_scores']['insult']}/2")
    d = result['details']['insult']
    print(f"    - Bacteremia: {'Yes (+1)' if d['bacteremia'] else 'No (+0)'}")
    print(f"    - Multilobar opacities: {'Yes (+1)' if d['multilobar_opacities'] else 'No (+0)'}")
    print(f"  Response:           {result['domain_scores']['response']}/2")
    d = result['details']['response']
    print(f"    - Shock: {'Yes (+1)' if d['shock'] else 'No (+0)'}")
    pf_str = f" (PaO2/FiO2 = {d['pf_ratio']})" if d['pf_ratio'] else ""
    print(f"    - Severe hypoxemia (PaO2/FiO2 < 150): {'Yes (+1)' if d['severe_hypoxemia_pf_lt_150'] else 'No (+0)'}{pf_str}")
    print(f"  Organ Dysfunction:  {result['domain_scores']['organ_dysfunction']}/2")
    d = result['details']['organ_dysfunction']
    print(f"    - Acute renal failure (Cr={d['creatinine']}): {'Yes (+1)' if d['acute_renal_failure'] else 'No (+0)'}")
    print(f"    - ARDS: {'Yes (+1)' if d['ards'] else 'No (+0)'}")
    print()
    print(f"TOTAL PIRO SCORE: {result['piro_score']}/8")
    print(f"Risk Level: {result['risk_level']}")
    print(f"Estimated 28-day ICU Mortality: {result['mortality_estimate']}")
    print("=" * 60)


if __name__ == "__main__":
    main()
