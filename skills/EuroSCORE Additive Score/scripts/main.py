#!/usr/bin/env python3
"""
EuroSCORE Additive Score Calculator

Estimates operative mortality risk for adult cardiac surgery using a simple
additive scoring system based on patient, cardiac, and operative factors.

Reference:
  Nashef SAM, Roques F, Michel P, et al. European system for cardiac
  operative risk evaluation (EuroSCORE). Eur J Cardiothorac Surg. 1999;16(1):9-13.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of row dicts.

    The MCP postgres_executor returns a JSON string in the format:
    [{'sql_id': 0, 'result': [<row dicts>]}]
    We need to extract the rows from the inner 'result' key.
    """
    if result is None:
        return []

    # Parse string to Python object
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    # Handle the standard MCP SQL response format: [{"sql_id": N, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and "result" in first_item:
            inner = first_item["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            return [inner] if inner else []
        # Already a list of row dicts
        return parsed

    # Handle dict with 'result' key
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, list):
            return inner
        if isinstance(inner, str):
            try:
                return json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        return [inner] if inner else []

    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all relevant clinical data from the EHR database."""

    # --- Patient demographics ---
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT pi.patient_id, pi.gender, pi.birth_date,
                       EXTRACT(YEAR FROM age(CURRENT_DATE, pi.birth_date)) AS age
                FROM patient_information pi
                WHERE pi.patient_id = '{patient_id}'
            """
        },
    )
    patient_info = parse_mcp_result(result)
    if not patient_info or patient_info[0].get("age") is None:
        # Fall back to examination_report for age
        result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT patient_id, gender, patient_age AS age
                    FROM examination_report
                    WHERE patient_id = '{patient_id}'
                    LIMIT 1
                """
            },
        )
        patient_info = parse_mcp_result(result2)

    # --- Laboratory results (creatinine) ---
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                  AND test_item_name ILIKE '%creatinine%'
                ORDER BY report_time DESC LIMIT 1
            """
        },
    )
    labs = parse_mcp_result(result)

    # --- Vital signs ---
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT weight, height, systolic_pressure, diastolic_pressure,
                       heart_rate, temperature
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                ORDER BY measure_time DESC LIMIT 1
            """
        },
    )
    vitals = parse_mcp_result(result)

    # --- Diagnostic records ---
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, main_flag
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                ORDER BY diagnosis_time DESC
            """
        },
    )
    diagnoses = parse_mcp_result(result)

    # --- Examination reports (echo) ---
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_findings, exam_conclusion, medical_history
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                  AND (exam_type ILIKE '%cardiac%' OR exam_type ILIKE '%echo%')
                ORDER BY report_time DESC LIMIT 1
            """
        },
    )
    echo = parse_mcp_result(result)

    # --- Admission record for clinical context ---
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT past_medical_history, physical_examination,
                       admission_diagnosis, personal_history, document_content
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                ORDER BY record_time DESC LIMIT 1
            """
        },
    )
    admission = parse_mcp_result(result)

    return {
        "patient_info": patient_info[0] if patient_info else {},
        "labs": labs or [],
        "vitals": vitals[0] if vitals else {},
        "diagnoses": diagnoses or [],
        "echo": echo[0] if echo else {},
        "admission": admission[0] if admission else {},
    }


def extract_clinical_variables(data: dict) -> dict:
    """Parse raw EHR data into structured clinical variables for EuroSCORE."""

    patient = data.get("patient_info", {})
    labs = data.get("labs", [])
    vitals = data.get("vitals", {})
    diagnoses = data.get("diagnoses", [])
    echo_findings = data.get("echo", {}).get("exam_findings", "")
    echo_conclusion = data.get("echo", {}).get("exam_conclusion", "")
    admission = data.get("admission", {})
    past_history = admission.get("past_medical_history", "") or ""
    personal_history = admission.get("personal_history", "") or ""
    document_content = admission.get("document_content", "") or ""
    diagnosis_text = admission.get("admission_diagnosis", "") or ""

    # Include diagnostic record names in combined text for better keyword detection
    diag_names = " ".join(d.get("diagnosis_name", "") for d in diagnoses)
    combined_text = f"{echo_findings} {echo_conclusion} {document_content} {diagnosis_text} {past_history} {diag_names}"
    combined_lower = combined_text.lower()

    # --- Age ---
    age = patient.get("age")
    if age is not None:
        age = int(age)
    else:
        # Try to extract from echo report
        import re
        age_match = re.search(r'(\d+)[\-]?year[\-]?old', combined_lower)
        if age_match:
            age = int(age_match.group(1))

    # --- Gender ---
    gender = patient.get("gender", "").strip().lower()

    # --- Creatinine ---
    creatinine = None
    for lab in labs:
        name = lab.get("test_item_name", "").lower()
        if "creatinine" in name:
            try:
                creatinine = float(lab.get("test_result", ""))
            except (ValueError, TypeError):
                pass
            break

    # --- Chronic lung disease ---
    lung_disease = False
    lung_keywords = ["bronchodilator", "copd", "chronic obstructive pulmonary",
                     "long-term bronchodilator"]
    # Check for negated forms first (broader patterns)
    lung_negation_patterns = ["no chronic lung disease", "no lung disease",
                              "no copd", "denies lung disease",
                              "no chronic obstructive", "denies copd",
                              "no inhaler", "no bronchodilator",
                              "no history of chronic lung disease",
                              "no history of lung disease",
                              "denies chronic lung disease",
                              "no history of chronic obstructive",
                              "no history of.*bronchodilator",
                              "no long-term bronchodilator",
                              "denies bronchodilator",
                              "denies long-term bronchodilator"]
    import re as _re
    has_lung_negation = any(
        _re.search(neg, combined_lower) for neg in lung_negation_patterns
    )
    # Also check if lung keywords appear only in negated contexts
    if not has_lung_negation:
        for kw in lung_keywords:
            if kw in combined_lower:
                # Check if the keyword appears in a negation context
                # Look backward from keyword position for negation words
                kw_idx = combined_lower.index(kw)
                preceding_text = combined_lower[max(0, kw_idx - 40):kw_idx]
                negation_words = ["no ", "not ", "denies ", "without ", "no history of "]
                if not any(nw in preceding_text for nw in negation_words):
                    lung_disease = True
                    break

    # --- Extracardiac arteriopathy ---
    extracardiac_arteriopathy = False
    arteriopathy_keywords = ["claudication", "carotid occlusion", "carotid stenosis",
                             "peripheral arterial disease", "abdominal aortic aneurysm",
                             "amputation for arterial"]
    for kw in arteriopathy_keywords:
        if kw in combined_lower:
            extracardiac_arteriopathy = True
            break

    # --- Neurological dysfunction ---
    neuro_dysfunction = False
    neuro_keywords = ["neurological dysfunction", "stroke with residual", "cerebrovascular accident with deficit",
                      "paresis", "paraplegia"]
    for kw in neuro_keywords:
        if kw in combined_lower:
            neuro_dysfunction = True
            break

    # --- Previous cardiac surgery ---
    prev_cardiac_surgery = False
    if "prior cardiac surgery" in combined_lower or "previous cardiac surgery" in combined_lower:
        # Check if it's negated
        if "no prior cardiac surgery" in combined_lower or "no previous cardiac surgery" in combined_lower:
            prev_cardiac_surgery = False
        else:
            prev_cardiac_surgery = True

    # --- Active endocarditis ---
    active_endocarditis = False
    # First check diagnostic records (most reliable source)
    endo_diagnosis = any(
        "endocarditis" in d.get("diagnosis_name", "").lower()
        for d in diagnoses
    )
    if endo_diagnosis:
        active_endocarditis = True
    elif "endocarditis" in combined_lower:
        # Check for negation patterns around endocarditis in combined text
        endo_negation_patterns = [r"\bno endocarditis\b", r"\bnot\b.{0,20}endocarditis",
                                  r"\bdenies endocarditis\b", r"\bwithout endocarditis\b",
                                  r"\bno history of endocarditis\b",
                                  r"\bno active endocarditis\b"]
        has_endo_negation = any(
            _re.search(pat, combined_lower) for pat in endo_negation_patterns
        )
        if not has_endo_negation:
            active_endocarditis = True

    # --- Critical preoperative state ---
    critical_state = False
    critical_keywords = ["ventricular tachycardia", "ventricular fibrillation", "aborted sudden death",
                         "cardiac massage", "cpr", "inotropic", "iabp", "intra-aortic balloon",
                         "preoperative ventilation", "acute renal failure", "anuria", "oliguria",
                         "acute kidney injury"]
    for kw in critical_keywords:
        if kw in combined_lower:
            # Ensure not negated
            negation_patterns = [f"no {kw}", f"without {kw}", f"denies {kw}"]
            if not any(np in combined_lower for np in negation_patterns):
                critical_state = True
                break

    # --- Unstable angina requiring IV nitrates ---
    unstable_angina = False
    if "iv nitrate" in combined_lower or "intravenous nitrate" in combined_lower:
        unstable_angina = True

    # --- LV function ---
    import re
    ef_value = None
    ef_match = re.search(r'ef[^a-z]*?(\d+)[\-–](\d+)%', combined_lower)
    if ef_match:
        ef_low = int(ef_match.group(1))
        ef_high = int(ef_match.group(2))
        ef_value = (ef_low + ef_high) / 2
    else:
        ef_match2 = re.search(r'ef[^a-z]*?(\d+)%', combined_lower)
        if ef_match2:
            ef_value = int(ef_match2.group(1))

    if ef_value is not None:
        if ef_value >= 50:
            lv_function = "Normal"
        elif ef_value >= 30:
            lv_function = "Moderate"
        else:
            lv_function = "Poor"
    else:
        if "poor lv function" in combined_lower or "poor systolic function" in combined_lower:
            lv_function = "Poor"
        elif "moderate lv dysfunction" in combined_lower or "moderately reduced" in combined_lower:
            lv_function = "Moderate"
        else:
            lv_function = "Normal"

    # --- Recent MI (within 90 days) ---
    recent_mi = False
    mi_keywords = ["myocardial infarction", "st-elevation mi", "stemi", "non-stemi",
                   "acute mi", "recent mi"]
    mi_negation_patterns = ["no mi", "no myocardial infarction",
                            "denies myocardial infarction",
                            "no history of myocardial infarction",
                            "no history of mi",
                            r"\bnot\b.{0,30}myocardial infarction",
                            "denies mi"]
    has_mi_negation = any(
        _re.search(pat, combined_lower) for pat in mi_negation_patterns
    )
    if not has_mi_negation:
        for kw in mi_keywords:
            if kw in combined_lower:
                # Also check preceding context for negation
                kw_idx = combined_lower.index(kw)
                preceding_text = combined_lower[max(0, kw_idx - 40):kw_idx]
                negation_words = ["no ", "not ", "denies ", "without ", "no history of "]
                if not any(nw in preceding_text for nw in negation_words):
                    recent_mi = True
                    break

    # --- Pulmonary hypertension (systolic PA pressure >60 mmHg) ---
    pulmonary_htn = False
    rvsp_match = re.search(r'rvsp[^0-9]*(\d+)', combined_lower)
    pasp_match = re.search(r'pasp[^0-9]*(\d+)', combined_lower)
    pa_match = re.search(r'pa (?:pressure|systolic)[^0-9]*(\d+)', combined_lower)
    pasp_value = None
    if rvsp_match:
        pasp_value = int(rvsp_match.group(1))
    elif pasp_match:
        pasp_value = int(pasp_match.group(1))
    elif pa_match:
        pasp_value = int(pa_match.group(1))

    if pasp_value is not None and pasp_value >= 60:
        pulmonary_htn = True
    elif "pulmonary hypertension" in combined_lower:
        # If pulmonary hypertension is mentioned, check if severe
        if "severe pulmonary hypertension" in combined_lower:
            pulmonary_htn = True

    # --- Emergency surgery ---
    emergency = False
    if "emergency" in combined_lower and "not emergency" not in combined_lower:
        # Emergency = operation before next working day
        if "urgent" in combined_lower and "emergency" not in combined_lower:
            emergency = False  # Urgent ≠ emergency in EuroSCORE
        else:
            # Only true if explicitly stated as emergency
            emergency = "emergency surgery" in combined_lower or "emergency operation" in combined_lower

    # --- Non-isolated CABG ---
    non_isolated_cabg = False
    # Valve surgery, aortic surgery, etc. are non-CABG
    valve_keywords = ["valve surgery", "valve repair", "valve replacement",
                      "mitral valve", "aortic valve", "tricuspid valve",
                      "valve intervention"]
    for kw in valve_keywords:
        if kw in combined_lower:
            non_isolated_cabg = True
            break

    # If the procedure is described as just CABG without valve, it's isolated CABG
    if "cabg" in combined_lower and not non_isolated_cabg:
        non_isolated_cabg = False
    # If no CABG mentioned but valve surgery is, it's non-isolated CABG
    elif not any(cabg_kw in combined_lower for cabg_kw in ["cabg", "bypass"]):
        if non_isolated_cabg:
            non_isolated_cabg = True

    # --- Surgery on thoracic aorta ---
    thoracic_aorta_surgery = False
    aorta_keywords = ["surgery on thoracic aorta", "ascending aorta replacement",
                      "aortic arch repair", "descending aorta surgery",
                      "aortic root abscess", "aortic root debridement",
                      "aortic root replacement", "root abscess"]
    for kw in aorta_keywords:
        if kw in combined_lower:
            thoracic_aorta_surgery = True
            break

    # --- Postinfarct septal rupture ---
    septal_rupture = False
    if "septal rupture" in combined_lower or "ventricular septal defect" in combined_lower:
        if "postinfarct" in combined_lower or "post-mi" in combined_lower or "after mi" in combined_lower:
            septal_rupture = True

    return {
        "age": age,
        "gender": gender,
        "creatinine_mg_dL": creatinine,
        "chronic_lung_disease": lung_disease,
        "extracardiac_arteriopathy": extracardiac_arteriopathy,
        "neurological_dysfunction": neuro_dysfunction,
        "previous_cardiac_surgery": prev_cardiac_surgery,
        "active_endocarditis": active_endocarditis,
        "critical_preoperative_state": critical_state,
        "unstable_angina_iv_nitrates": unstable_angina,
        "lv_function": lv_function,
        "ef_value": ef_value,
        "recent_mi_90_days": recent_mi,
        "pulmonary_htn_gt60": pulmonary_htn,
        "pasp_value": pasp_value,
        "emergency_surgery": emergency,
        "non_isolated_cabg": non_isolated_cabg,
        "thoracic_aorta_surgery": thoracic_aorta_surgery,
        "postinfarct_septal_rupture": septal_rupture,
    }


def calculate_euroscore_additive(v: dict) -> dict:
    """
    Calculate the EuroSCORE Additive Score.

    Returns the total score and a detailed breakdown of each factor.
    """
    score = 0
    breakdown = []

    # --- PATIENT-RELATED FACTORS ---

    # 1. Age (per 5-year increment over 60)
    age = v.get("age", 0) or 0
    if age >= 75:
        age_pts = 3
    elif age >= 70:
        age_pts = 2
    elif age >= 60:
        age_pts = 1
    else:
        age_pts = 0
    score += age_pts
    breakdown.append(("Age ({} years)".format(age), age_pts))

    # 2. Female sex
    gender = v.get("gender", "")
    gender_pts = 1 if gender == "female" else 0
    score += gender_pts
    breakdown.append(("Female sex", gender_pts))

    # 3. Chronic lung disease
    lung_pts = 1 if v.get("chronic_lung_disease", False) else 0
    score += lung_pts
    breakdown.append(("Chronic lung disease", lung_pts))

    # 4. Extracardiac arteriopathy
    arteriopathy_pts = 2 if v.get("extracardiac_arteriopathy", False) else 0
    score += arteriopathy_pts
    breakdown.append(("Extracardiac arteriopathy", arteriopathy_pts))

    # 5. Neurological dysfunction
    neuro_pts = 2 if v.get("neurological_dysfunction", False) else 0
    score += neuro_pts
    breakdown.append(("Neurological dysfunction", neuro_pts))

    # 6. Previous cardiac surgery
    prev_surg_pts = 3 if v.get("previous_cardiac_surgery", False) else 0
    score += prev_surg_pts
    breakdown.append(("Previous cardiac surgery", prev_surg_pts))

    # 7. Renal dysfunction (creatinine)
    creat = v.get("creatinine_mg_dL")
    if creat is not None and creat > 2.26:
        renal_pts = 2
        renal_desc = "Creatinine {:.1f} mg/dL (>2.26)".format(creat)
    elif creat is not None and creat >= 1.5:
        renal_pts = 1
        renal_desc = "Creatinine {:.1f} mg/dL (1.5–2.26)".format(creat)
    else:
        renal_pts = 0
        renal_desc = "Creatinine {:.1f} mg/dL (≤1.5)".format(creat) if creat else "Creatinine N/A"
    score += renal_pts
    breakdown.append((renal_desc, renal_pts))

    # 8. Active endocarditis
    endo_pts = 6 if v.get("active_endocarditis", False) else 0
    score += endo_pts
    breakdown.append(("Active endocarditis (on antibiotics)", endo_pts))

    # 9. Critical preoperative state
    critical_pts = 3 if v.get("critical_preoperative_state", False) else 0
    score += critical_pts
    breakdown.append(("Critical preoperative state", critical_pts))

    # --- CARDIAC-RELATED FACTORS ---

    # 10. Unstable angina requiring IV nitrates
    angina_pts = 3 if v.get("unstable_angina_iv_nitrates", False) else 0
    score += angina_pts
    breakdown.append(("Unstable angina (IV nitrates)", angina_pts))

    # 11. LV dysfunction
    lv_func = v.get("lv_function", "Normal")
    if lv_func == "Poor":
        lv_pts = 6
    elif lv_func == "Moderate":
        lv_pts = 3
    else:
        lv_pts = 0
    ef_val = v.get("ef_value")
    lv_desc = "LV function {} (EF {}%)".format(
        lv_func, "{:.0f}".format(ef_val) if ef_val else "N/A")
    score += lv_pts
    breakdown.append((lv_desc, lv_pts))

    # 12. Recent MI (<90 days)
    mi_pts = 2 if v.get("recent_mi_90_days", False) else 0
    score += mi_pts
    breakdown.append(("Recent MI (<90 days)", mi_pts))

    # 13. Pulmonary hypertension (systolic PA pressure >60 mmHg)
    phtn_pts = 2 if v.get("pulmonary_htn_gt60", False) else 0
    score += phtn_pts
    pasp = v.get("pasp_value")
    phtn_desc = "Pulmonary hypertension (sPAP {} mmHg)".format(pasp if pasp else "N/A")
    breakdown.append((phtn_desc, phtn_pts))

    # --- OPERATION-RELATED FACTORS ---

    # 14. Emergency surgery
    emerg_pts = 6 if v.get("emergency_surgery", False) else 0
    score += emerg_pts
    breakdown.append(("Emergency surgery", emerg_pts))

    # 15. Non-isolated CABG
    non_cabg_pts = 2 if v.get("non_isolated_cabg", False) else 0
    score += non_cabg_pts
    breakdown.append(("Non-isolated CABG (valve/other)", non_cabg_pts))

    # 16. Surgery on thoracic aorta
    aorta_pts = 3 if v.get("thoracic_aorta_surgery", False) else 0
    score += aorta_pts
    breakdown.append(("Surgery on thoracic aorta", aorta_pts))

    # 17. Postinfarct septal rupture
    septal_pts = 4 if v.get("postinfarct_septal_rupture", False) else 0
    score += septal_pts
    breakdown.append(("Postinfarct septal rupture", septal_pts))

    # --- Risk category ---
    if score <= 2:
        risk_category = "Low"
    elif score <= 5:
        risk_category = "Moderate"
    elif score <= 9:
        risk_category = "High"
    elif score <= 13:
        risk_category = "Very High"
    else:
        risk_category = "Extremely High"

    mortality_ranges = {
        "Low": "<3%",
        "Moderate": "3–7%",
        "High": "7–15%",
        "Very High": "15–25%",
        "Extremely High": ">25%",
    }

    return {
        "additive_score": score,
        "risk_category": risk_category,
        "approximate_mortality_pct": score,
        "mortality_range": mortality_ranges.get(risk_category, "N/A"),
        "breakdown": breakdown,
    }


def format_output(result: dict) -> str:
    """Format the calculation result for display."""
    lines = []
    lines.append("=" * 60)
    lines.append("EuroSCORE Additive Score Calculator")
    lines.append("=" * 60)
    lines.append("")
    lines.append("Factor Breakdown:")
    lines.append("-" * 45)
    for desc, pts in result["breakdown"]:
        lines.append(f"  {desc:<40} {pts:>3} pt{'s' if pts != 1 else ' '} ")
    lines.append("-" * 45)
    lines.append(f"  {'TOTAL ADDITIVE SCORE':<40} {result['additive_score']:>3} pts")
    lines.append("")
    lines.append(f"Risk Category:            {result['risk_category']}")
    lines.append(f"Approximate Mortality:    {result.get('mortality_range', '~' + str(result['approximate_mortality_pct']) + '%')} (additive score ≈ {result['additive_score']}%)")
    lines.append("")
    lines.append("Note: The additive model tends to underestimate risk at")
    lines.append("high scores and overestimate at low scores. For high-risk")
    lines.append("patients, consider logistic EuroSCORE or EuroSCORE II.")
    lines.append("=" * 60)
    return "\n".join(lines)


async def main(patient_id: str) -> None:
    """Main entry point: query data, calculate, and display EuroSCORE."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Retrieve patient data from EHR
        data = await query_patient_data(patient_id, manager)

        # Step 2: Extract clinical variables
        variables = extract_clinical_variables(data)

        # Step 3: Calculate EuroSCORE Additive
        result = calculate_euroscore_additive(variables)

        # Step 4: Display results
        print(format_output(result))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate EuroSCORE Additive Score for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
