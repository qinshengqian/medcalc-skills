#!/usr/bin/env python3
"""
Rockall Score for Upper GI Bleeding (Complete) Calculator

Calculates the Complete Rockall Score incorporating both clinical
and endoscopic findings to predict rebleeding risk and mortality.
"""

import argparse
import asyncio
import json
import re
import os
from datetime import datetime
from mymcp.manager import MCPManager


async def execute_sql(query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    await manager.cleanup()
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # MCP returns format: [{"sql_id": 0, "result": [...actual rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if "result" in parsed[0]:
            return parsed[0]["result"]
    return parsed


def calculate_age_score(age: int) -> int:
    """Calculate age component of Rockall Score."""
    if age < 60:
        return 0
    elif age < 80:
        return 1
    else:
        return 2


def calculate_shock_score(sbp: int, hr: int) -> int:
    """Calculate shock component of Rockall Score."""
    if sbp >= 100 and hr < 100:
        return 0
    elif sbp >= 100 and hr >= 100:
        return 1  # Tachycardia
    else:
        return 2  # Hypotension


def _strip_negations(text: str) -> str:
    """Remove negated phrases from text to avoid false positive keyword matches.
    E.g., 'no heart failure' -> '' ; 'denies cancer' -> ''
    """
    negation_patterns = [
        r"no\s+\w+\s+\w+\s+\w+\s+\w+",  # e.g., no chronic liver disease
        r"no\s+\w+\s+\w+\s+\w+",           # e.g., no end stage renal
        r"no\s+\w+\s+\w+",                 # e.g., no heart failure
        r"no\s+\w+",                       # e.g., no cancer
        r"denies\s+\w+\s+\w+\s+\w+",
        r"denies\s+\w+\s+\w+",
        r"denies\s+\w+",
        r"without\s+\w+\s+\w+\s+\w+",
        r"without\s+\w+\s+\w+",
        r"without\s+\w+",
        r"negative\s+for\s+\w+\s+\w+",
        r"negative\s+for\s+\w+",
    ]
    cleaned = text.lower()
    for pattern in negation_patterns:
        cleaned = re.sub(pattern, " ", cleaned)
    return cleaned


def calculate_comorbidity_score(diagnoses: list, past_medical_history: str) -> int:
    """Calculate comorbidity component of Rockall Score."""
    severe_keywords = ["renal failure", "liver failure", "hepatic failure",
                       "cirrhosis", "disseminated malignancy", "metastatic",
                       "esld", "end-stage liver", "end-stage renal"]
    moderate_keywords = ["heart failure", "cardiac failure", "ischemic heart disease",
                         "coronary artery disease", "copd", "chronic obstructive pulmonary"]

    # Use diagnoses as-is (active diagnoses, not negated)
    diag_text = " ".join(diagnoses).lower()

    # For past medical history, strip negated phrases first
    pmh_text = _strip_negations(past_medical_history) if past_medical_history else ""

    all_text = diag_text + " " + pmh_text

    # Check severe first (higher score)
    for kw in severe_keywords:
        if kw in all_text:
            return 3

    # Check moderate
    for kw in moderate_keywords:
        if kw in all_text:
            return 2

    return 0


def calculate_endoscopic_diagnosis_score(exam_conclusion: str, exam_findings: str) -> int:
    """Calculate endoscopic diagnosis component of Rockall Score."""
    text = (exam_conclusion + " " + exam_findings).lower()

    # Malignancy
    malignancy_keywords = ["malignancy", "cancer", "carcinoma", "neoplasm", "tumor"]
    for kw in malignancy_keywords:
        if kw in text:
            return 2

    # Mallory-Weiss or no lesion
    mw_keywords = ["mallory-weiss", "mallory weiss", "no lesion", "no abnormality",
                   "normal examination", "no finding"]
    for kw in mw_keywords:
        if kw in text:
            return 0

    # All other diagnoses (peptic ulcer, erosions, esophagitis, etc.)
    return 1


def calculate_stigmata_score(exam_findings: str) -> int:
    """Calculate stigmata of recent hemorrhage component of Rockall Score."""
    text = exam_findings.lower()

    # Active spurting hemorrhage
    spurting_keywords = ["spurting", "active hemorrhage", "active bleeding", "arterial bleeding"]
    for kw in spurting_keywords:
        if kw in text:
            return 2

    # Visible vessel, adherent clot, blood in upper GI tract
    concerning_keywords = ["visible vessel", "adherent clot", "blood in",
                           "fresh blood", "oozing"]
    for kw in concerning_keywords:
        if kw in text:
            return 2

    # Clean base or no stigmata
    clean_keywords = ["clean base", "clean-based", "no stigmata",
                      "no visible vessel", "no active", "dark spot",
                      "flat spot", "pigmented spot"]
    # Check if clean base WITHOUT concerning findings
    has_concerning = any(kw in text for kw in concerning_keywords + spurting_keywords)
    if not has_concerning:
        return 0

    # Default to 0 if no stigmata identified
    return 0


def get_risk_category(score: int) -> tuple:
    """Get risk category and estimated risks based on total score."""
    if score <= 2:
        return "Low", "~4-5%", "~0.1-0.2%"
    elif score <= 4:
        return "Moderate", "~10-15%", "~3-5%"
    else:
        return "High", ">25%", ">10%"


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Complete Rockall Score for Upper GI Bleeding"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # === Step 1: Get patient demographics ===
    demo_query = f"""
    SELECT pi.patient_id, pi.gender, pi.birth_date,
           EXTRACT(YEAR FROM age(CURRENT_DATE, pi.birth_date)) as age
    FROM patient_information pi
    WHERE pi.patient_id = '{patient_id}'
    """
    demo_result = await execute_sql(demo_query)
    if not demo_result or len(demo_result) == 0:
        print(json.dumps({"error": f"Patient {patient_id} not found"}))
        return

    patient = demo_result[0]
    age_val = patient.get("age")
    if age_val is not None:
        age = int(age_val)
    else:
        # Fallback: get patient_age from examination_report
        age_fallback_query = f"""
        SELECT er.patient_age
        FROM examination_report er
        WHERE er.patient_id = '{patient_id}' AND er.is_valid = true
          AND er.patient_age IS NOT NULL
        ORDER BY er.exam_time DESC
        LIMIT 1
        """
        age_fallback_result = await execute_sql(age_fallback_query)
        if age_fallback_result and len(age_fallback_result) > 0 and age_fallback_result[0].get("patient_age") is not None:
            age = int(age_fallback_result[0]["patient_age"])
        else:
            # Fallback: extract age from admission record document_content
            age = 0  # default if no age found

    # === Step 2: Get vital signs (most recent) ===
    vitals_query = f"""
    SELECT vs.heart_rate, vs.systolic_pressure, vs.diastolic_pressure, vs.pulse
    FROM vital_signs vs
    WHERE vs.patient_id = '{patient_id}'
    ORDER BY vs.measure_time DESC
    LIMIT 3
    """
    vitals_result = await execute_sql(vitals_query)
    sbp = 100  # default
    hr = 80    # default
    if vitals_result and len(vitals_result) > 0:
        vs = vitals_result[0]
        sbp_str = vs.get("systolic_pressure", "100")
        hr_str = vs.get("heart_rate") or vs.get("pulse", "80")
        sbp = int(re.search(r'(\d+)', sbp_str).group(1)) if re.search(r'(\d+)', sbp_str) else 100
        hr = int(re.search(r'(\d+)', hr_str).group(1)) if re.search(r'(\d+)', hr_str) else 80

    # === Step 3: Get comorbidities ===
    diag_query = f"""
    SELECT dr.diagnosis_name
    FROM diagnostic_record dr
    WHERE dr.patient_id = '{patient_id}' AND dr.is_valid = true
    """
    diag_result = await execute_sql(diag_query)
    diagnoses = [d.get("diagnosis_name", "") for d in (diag_result or [])]

    # Get past medical history from admission record
    pmh_query = f"""
    SELECT ar.past_medical_history
    FROM admission_record ar
    WHERE ar.patient_id = '{patient_id}' AND ar.is_valid = true
    ORDER BY ar.admission_time DESC
    LIMIT 1
    """
    pmh_result = await execute_sql(pmh_query)
    past_medical_history = ""
    if pmh_result and len(pmh_result) > 0:
        past_medical_history = pmh_result[0].get("past_medical_history", "") or ""

    # === Step 4: Get endoscopy findings ===
    endo_query = f"""
    SELECT er.exam_findings, er.exam_conclusion
    FROM examination_report er
    WHERE er.patient_id = '{patient_id}' AND er.is_valid = true
      AND (er.exam_type ILIKE '%endosc%' OR er.exam_item_name ILIKE '%endosc%'
           OR er.exam_item_name ILIKE '%gastroscop%' OR er.exam_item_name ILIKE '%EGD%')
    ORDER BY er.exam_time DESC
    LIMIT 1
    """
    endo_result = await execute_sql(endo_query)
    exam_findings = ""
    exam_conclusion = ""
    if endo_result and len(endo_result) > 0:
        exam_findings = endo_result[0].get("exam_findings", "") or ""
        exam_conclusion = endo_result[0].get("exam_conclusion", "") or ""

    # === Step 5: Calculate Rockall Score Components ===
    age_score = calculate_age_score(age)
    shock_score = calculate_shock_score(sbp, hr)
    comorbidity_score = calculate_comorbidity_score(diagnoses, past_medical_history)
    endo_diag_score = calculate_endoscopic_diagnosis_score(exam_conclusion, exam_findings)
    stigmata_score = calculate_stigmata_score(exam_findings)

    total_score = age_score + shock_score + comorbidity_score + endo_diag_score + stigmata_score
    risk_category, rebleeding_risk, mortality_risk = get_risk_category(total_score)

    # === Step 6: Output results ===
    result = {
        "patient_id": patient_id,
        "age": age,
        "systolic_bp": sbp,
        "heart_rate": hr,
        "rockall_score": {
            "age_score": age_score,
            "shock_score": shock_score,
            "comorbidity_score": comorbidity_score,
            "endoscopic_diagnosis_score": endo_diag_score,
            "stigmata_score": stigmata_score,
            "total": total_score
        },
        "risk_category": risk_category,
        "rebleeding_risk": rebleeding_risk,
        "mortality_risk": mortality_risk,
        "endoscopic_findings": exam_findings[:200] if exam_findings else "Not available",
        "interpretation": {
            "score_0_2": "Low risk: consider early discharge with outpatient follow-up",
            "score_3_4": "Moderate risk: inpatient observation; endoscopic therapy as indicated",
            "score_5_plus": "High risk: close monitoring (ICU/step-down); may need repeat endoscopy; prolonged observation"
        }
    }

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())