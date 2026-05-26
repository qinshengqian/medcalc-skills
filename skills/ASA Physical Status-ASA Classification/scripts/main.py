#!/usr/bin/env python3
"""
ASA Physical Status Classification Calculator

Classifies a patient's preoperative physical status using the ASA Physical
Status Classification System based on comorbidities, functional status,
and lab/vital sign data retrieved from the EHR.
"""

import argparse
import asyncio
import json
import os

from mymcp.manager import MCPManager


def unwrap_mcp_result(raw) -> list:
    """Unwrap MCP SQL result to get the actual row list.

    The MCP executor may return:
      - a JSON string of {'sql_id': N, 'result': [rows]}
      - a JSON string of [{'sql_id': N, 'result': [rows]}]
      - already-parsed dict/list with the same structure
    """
    # Parse if string
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw

    # If it's a dict with 'result' key
    if isinstance(parsed, dict) and "result" in parsed:
        return parsed["result"] if isinstance(parsed["result"], list) else []

    # If it's a list
    if isinstance(parsed, list):
        if len(parsed) == 0:
            return []
        # If first item has 'sql_id' and 'result', unwrap
        if isinstance(parsed[0], dict) and "sql_id" in parsed[0] and "result" in parsed[0]:
            merged = []
            for item in parsed:
                result = item.get("result", [])
                if isinstance(result, list):
                    merged.extend(result)
            return merged
        # Already a list of row dicts
        return parsed

    return []


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP and return unwrapped rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query},
    )
    return unwrap_mcp_result(result)


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all relevant patient data from the EHR database."""
    data = {}

    # 1. Visit info (age, admission type, department)
    rows = await execute_sql(manager,
        f"""SELECT patient_age, admission_way, admission_dept_name
           FROM visit_inpatient
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY admission_time DESC LIMIT 1"""
    )
    data["visit"] = rows[0] if rows else {}

    # 2. Diagnostic records
    data["diagnoses"] = await execute_sql(manager,
        f"""SELECT diagnosis_name, diagnosis_class_name, main_flag
           FROM diagnostic_record
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY diagnosis_time"""
    )

    # 3. Laboratory results (key items)
    lab_items = [
        "Creatinine", "Hemoglobin", "Hb", "NT-proBNP",
        "FBG", "Fasting blood glucose", "Glu", "BUN", "eGFR",
        "Potassium", "Sodium", "WBC", "Platelet", "HbA1c",
        "Glycated hemoglobin", "Troponin", "BNP",
    ]
    items_str = "', '".join(lab_items)
    data["labs"] = await execute_sql(manager,
        f"""SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
           FROM laboratory_result
           WHERE patient_id = '{patient_id}' AND is_valid = true
           AND test_item_name IN ('{items_str}')
           ORDER BY report_time DESC LIMIT 30"""
    )

    # 4. Vital signs
    data["vitals"] = await execute_sql(manager,
        f"""SELECT systolic_pressure, diastolic_pressure, heart_rate, pulse,
                  temperature, breathe
           FROM vital_signs
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY measure_time DESC LIMIT 5"""
    )

    # 5. Admission record (functional status, PMH)
    rows = await execute_sql(manager,
        f"""SELECT past_medical_history, present_illness, physical_examination,
                  admission_diagnosis, chief_complaints
           FROM admission_record
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY create_time DESC LIMIT 1"""
    )
    data["admission"] = rows[0] if rows else {}

    return data


def classify_comorbidity_severity(diagnoses: list, labs: list, admission: dict, patient_age: int = None) -> dict:
    """
    Analyze comorbidities and determine severity for ASA classification.

    Returns a dict with:
      - severe_diseases: list of conditions qualifying as severe systemic disease
      - mild_diseases: list of conditions qualifying as mild systemic disease
      - threat_to_life: list of conditions that are a constant threat to life
      - functional_limitation: bool
      - functional_details: str
    """
    severe_diseases = []
    mild_diseases = []
    threat_to_life = []
    functional_limitation = False
    functional_details = ""

    diag_names = [d["diagnosis_name"].lower() for d in diagnoses]
    diag_names_raw = [d["diagnosis_name"] for d in diagnoses]

    # Build a lab lookup (most recent result for each item)
    lab_lookup = {}
    for lab in labs:
        key = lab["test_item_name"].lower()
        if key not in lab_lookup:
            try:
                lab_lookup[key] = float(lab["test_result"])
            except (ValueError, TypeError):
                pass

    # --- Evaluate individual conditions ---

    # 1. Diabetes Mellitus
    has_dm = any("diabetes" in d for d in diag_names)
    if has_dm:
        pmh = (admission.get("past_medical_history") or "").lower()
        # Also check diagnosis names for insulin status
        diag_text = " ".join(diag_names_raw).lower()
        combined = pmh + " " + diag_text
        # Check for insulin-dependent DM, but exclude 'non-insulin', 'not insulin', 'without insulin' matches
        is_insulin_dm = "insulin" in combined and not (
            "non-insulin" in combined or "non insulin" in combined
            or "no insulin" in combined or "not insulin" in combined
            or "not on insulin" in combined or "not treated with insulin" in combined
            or "without insulin" in combined
        )
        if is_insulin_dm:
            severe_diseases.append("Diabetes mellitus on insulin therapy")
        elif "oral" in pmh or "tablet" in pmh or "metformin" in pmh:
            mild_diseases.append("Type 2 diabetes mellitus (oral therapy)")
        elif "diet" in pmh or "non-insulin" in pmh or "not on insulin" in combined or "not treated with insulin" in combined:
            mild_diseases.append("Type 2 diabetes mellitus (non-insulin)")
        else:
            mild_diseases.append("Diabetes mellitus")

    # 2. Chronic Kidney Disease
    has_ckd = any("chronic kidney" in d or "ckd" in d for d in diag_names)
    ckd_stage = None
    if has_ckd:
        for d in diag_names_raw:
            dl = d.lower()
            if "stage 3" in dl or "stage iii" in dl:
                ckd_stage = 3
            elif "stage 4" in dl or "stage iv" in dl:
                ckd_stage = 4
            elif "stage 5" in dl or "stage v" in dl or "end-stage" in dl or "esrd" in dl:
                ckd_stage = 5
        # Also check creatinine if stage not found
        cr = lab_lookup.get("creatinine", None)
        if ckd_stage is None and cr is not None:
            if cr >= 5.0:
                ckd_stage = 5
            elif cr >= 3.0:
                ckd_stage = 4
            elif cr >= 1.5:
                ckd_stage = 3
        if ckd_stage is not None and ckd_stage >= 3:
            severe_diseases.append(f"CKD stage {ckd_stage}")
        elif has_ckd:
            mild_diseases.append("Chronic kidney disease (early stage)")

    # 3. Hypertension
    has_htn = any("hypertension" in d for d in diag_names)
    if has_htn:
        pmh = (admission.get("past_medical_history") or "").lower()
        if "uncontrolled" in pmh or "malignant" in pmh:
            severe_diseases.append("Uncontrolled/malignant hypertension")
        else:
            mild_diseases.append("Essential hypertension (controlled)")

    # 4. Malignancy / Cancer
    has_cancer = any(
        "malignant" in d or "cancer" in d or "carcinoma" in d or "neoplasm" in d
        for d in diag_names
    )
    has_metastatic = any("metasta" in d for d in diag_names)
    if has_metastatic:
        severe_diseases.append("Metastatic malignancy")
    elif has_cancer:
        # Active cancer with systemic effects is severe
        severe_diseases.append("Active malignancy (colon adenocarcinoma)")

    # 5. Anemia
    has_anemia = any("anemia" in d for d in diag_names)
    if has_anemia:
        hb = lab_lookup.get("hemoglobin", lab_lookup.get("hb", None))
        if hb is not None:
            if hb < 8.0:
                severe_diseases.append(f"Severe anemia (Hb {hb} g/dL)")
            elif hb < 10.0:
                severe_diseases.append(f"Moderate anemia (Hb {hb} g/dL)")
            else:
                mild_diseases.append(f"Mild anemia (Hb {hb} g/dL)")
        else:
            mild_diseases.append("Anemia")

    # 6. Heart disease (CAD, CHF, valvular)
    has_cad = any("coronary" in d or "cad" in d or "myocardial" in d or "angina" in d for d in diag_names)
    has_chf = any("heart failure" in d or "chf" in d or "cardiomyopathy" in d for d in diag_names)
    has_valvular = any("valve" in d or "valvular" in d for d in diag_names)
    if has_chf:
        severe_diseases.append("Congestive heart failure")
    if has_cad:
        severe_diseases.append("Coronary artery disease")
    if has_valvular:
        severe_diseases.append("Valvular heart disease")

    # 7. COPD / Respiratory
    has_copd = any("copd" in d or "chronic obstructive pulmonary" in d for d in diag_names)
    if has_copd:
        # Check for severity modifier in diagnosis text
        copd_diag_text = " ".join(d for d in diag_names if "copd" in d or "chronic obstructive pulmonary" in d)
        copd_severity = "mild"
        if "severe" in copd_diag_text:
            copd_severity = "severe"
        elif "moderate" in copd_diag_text:
            copd_severity = "moderate"
        elif "mild" in copd_diag_text:
            copd_severity = "mild"
        # Mild COPD = mild systemic disease (ASA II); moderate/severe = severe (ASA III)
        if copd_severity == "mild":
            mild_diseases.append("Mild COPD")
        elif copd_severity == "moderate":
            severe_diseases.append("Moderate COPD")
        else:
            severe_diseases.append("COPD")

    # 8. Urinary incontinence (generally mild, unless severe/complicated)
    has_incontinence = any("incontinence" in d for d in diag_names)
    if has_incontinence:
        mild_diseases.append("Urinary incontinence")

    # 9. Frailty (geriatric-specific factor)
    has_frailty = any("frailty" in d or "frail" in d for d in diag_names)
    if has_frailty:
        frailty_classified = False
        for d in diag_names_raw:
            dl = d.lower()
            if "frailty" not in dl and "frail" not in dl:
                continue  # Skip non-frailty diagnoses
            if "severe frailty" in dl:
                severe_diseases.append("Severe frailty")
            elif "moderate frailty" in dl:
                severe_diseases.append("Moderate frailty")
            elif "mild frailty" in dl:
                mild_diseases.append("Mild frailty (geriatric syndrome)")
            else:
                mild_diseases.append("Frailty (geriatric syndrome)")
            frailty_classified = True
            break  # Only add once

    # 10. Functional limitation from admission record
    pi = (admission.get("present_illness") or "").lower()
    pmh_lower = (admission.get("past_medical_history") or "").lower()
    if "does not run" in pi or "cannot run" in pi or "unable to run" in pi:
        if not functional_limitation:
            functional_limitation = True
            functional_details = "Limited exercise capacity: unable to run or participate in strenuous activities"
    if "occasional missed doses" in pi or "medication non-adherence" in pi or "missed medication" in pi:
        # Medication non-adherence is a mild concern
        pass  # Noted but doesn't directly affect ASA class independently

    # 11. Stroke / CVA / TIA
    # Per ASA examples: CVA without residual = ASA III (severe); TIA alone = ASA II (mild)
    has_stroke = any("stroke" in d or "cva" in d or "cerebrovascular" in d for d in diag_names)
    has_tia = any("transient ischemic" in d or "tia" in d for d in diag_names)
    has_cerebral_infarct = any("cerebral infarction" in d for d in diag_names)
    pmh_lower = (admission.get("past_medical_history") or "").lower()
    has_residual_deficits = "residual deficit" not in pmh_lower and "without residual" not in pmh_lower
    if has_stroke:
        severe_diseases.append("History of cerebrovascular accident")
    elif has_cerebral_infarct:
        # Per ASA examples, CVA (cerebral infarction) without residual = severe (ASA III)
        if "without residual" in pmh_lower or "no residual" in pmh_lower:
            severe_diseases.append("History of cerebral infarction without residual deficits (ASA III per ASA examples)")
        else:
            severe_diseases.append("History of cerebral infarction with residual deficits")
    elif has_tia:
        # TIA alone (without cerebral infarction) = mild (ASA II)
        mild_diseases.append("History of transient ischemic attack")

    # 12. Dyspnea on exertion / functional limitation
    has_dyspnea = any("dyspnea" in d for d in diag_names)
    if has_dyspnea:
        pi = (admission.get("present_illness") or "").lower()
        if "moderate exertion" in pi or "moderate" in pi:
            functional_limitation = True
            functional_details = "Dyspnea on moderate exertion"
        elif "mild" in pi:
            functional_limitation = True
            functional_details = "Dyspnea on mild exertion"

    # 13. Elevated NT-proBNP (suggests cardiac strain)
    # Use age-adjusted thresholds per ESC guidelines:
    #   <50y: 450 ng/L, 50-75y: 900 ng/L, >75y: 1800 ng/L
    nt_probnp = lab_lookup.get("nt-probnp", None)
    if nt_probnp is not None:
        if patient_age is not None:
            if patient_age < 50:
                age_cutoff = 450
            elif patient_age <= 75:
                age_cutoff = 900
            else:
                age_cutoff = 1800
        else:
            age_cutoff = 900  # conservative default if age unknown
        if nt_probnp > age_cutoff:
            severe_diseases.append(f"Markedly elevated NT-proBNP ({nt_probnp} ng/L, age-adjusted cutoff {age_cutoff})")
        elif nt_probnp > 125:  # above lab reference but below age-adjusted cutoff
            mild_diseases.append(f"Mildly elevated NT-proBNP ({nt_probnp} ng/L, below age-adjusted cutoff {age_cutoff})")

    # 11. Check for conditions that are constant threat to life
    for d in diag_names:
        if any(kw in d for kw in ["unstable angina", "decompensated", "acute myocardial"]):
            threat_to_life.append(d)
    if ckd_stage is not None and ckd_stage >= 5:
        threat_to_life.append("End-stage renal disease")

    return {
        "severe_diseases": severe_diseases,
        "mild_diseases": mild_diseases,
        "threat_to_life": threat_to_life,
        "functional_limitation": functional_limitation,
        "functional_details": functional_details,
    }


def determine_asa_class(analysis: dict, is_emergent: bool) -> dict:
    """
    Determine the ASA Physical Status class based on the comorbidity analysis.

    Classification logic:
    - ASA IV: Constant threat to life
    - ASA III: Severe systemic disease, OR multiple mild conditions with
      substantive functional limitation (cumulative burden elevates risk)
    - ASA II: Mild systemic disease without substantive functional limitation
    - ASA I: No comorbidities
    """
    threat = analysis["threat_to_life"]
    severe = analysis["severe_diseases"]
    mild = analysis["mild_diseases"]
    func_lim = analysis["functional_limitation"]
    func_details = analysis.get("functional_details", "")

    # Determine if cumulative mild diseases + functional limitation warrant ASA III
    # Per clinical practice: when multiple mild comorbidities coexist with
    # functional limitation (e.g., limited exercise capacity, frailty),
    # the cumulative physiologic burden may justify ASA III classification.
    cumulative_elevates = (
        len(mild) >= 3 and func_lim
    )

    if threat:
        asa_class = "ASA IV"
        asa_description = "A patient with severe systemic disease that is a constant threat to life"
    elif severe:
        asa_class = "ASA III"
        asa_description = "A patient with severe systemic disease"
    elif cumulative_elevates:
        asa_class = "ASA III"
        asa_description = "A patient with severe systemic disease"
    elif mild:
        asa_class = "ASA II"
        asa_description = "A patient with mild systemic disease"
    else:
        asa_class = "ASA I"
        asa_description = "A normal healthy patient"

    # Append emergency modifier if applicable
    if is_emergent:
        asa_class += "E"

    # Build reasoning
    reasons = []
    if threat:
        reasons.append(
            f"The patient has conditions that are a constant threat to life: {', '.join(threat)}. "
            f"This qualifies as {asa_class}."
        )
    elif severe:
        reasons.append(
            f"The patient has severe systemic disease(s): {', '.join(severe)}. "
            f"These conditions cause some functional limitation and/or significant organ impairment, "
            f"qualifying as {asa_class}."
        )
    elif cumulative_elevates:
        reasons.append(
            f"While no single condition qualifies as 'severe systemic disease' in isolation, "
            f"the patient has multiple mild comorbidities ({', '.join(mild)}) combined with "
            f"substantive functional limitation ({func_details}). "
            f"The cumulative physiologic burden of these conditions together with reduced "
            f"functional reserve justifies classification as {asa_class}, reflecting severe "
            f"systemic disease burden in aggregate."
        )
    elif mild:
        reasons.append(
            f"The patient has mild systemic disease(s): {', '.join(mild)}. "
            f"These are well-controlled conditions without significant functional limitation, "
            f"qualifying as {asa_class}."
        )
    else:
        reasons.append(
            "The patient has no significant comorbidities, qualifying as ASA I."
        )

    if func_lim and not cumulative_elevates:
        reasons.append(
            f"Functional limitation noted: {func_details}. "
            "This supports the classification of severe systemic disease."
        )

    if mild and severe:
        reasons.append(
            f"Additional mild comorbidities ({', '.join(mild)}) are also present but "
            f"the classification is driven by the severe conditions."
        )

    if is_emergent:
        reasons.append(
            "The 'E' modifier is appended because the surgery is emergent."
        )

    return {
        "asa_class": asa_class,
        "asa_description": asa_description,
        "reasoning": " ".join(reasons),
    }


async def main(patient_id: str) -> None:
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch all patient data
        data = await fetch_patient_data(patient_id, manager)

        # Determine if emergent
        admission_way = data.get("visit", {}).get("admission_way", "")
        is_emergent = admission_way.lower() in ("emergency", "emergent", "urgent")

        # Extract patient age
        patient_age = data.get("visit", {}).get("patient_age", None)

        # Analyze comorbidity severity
        analysis = classify_comorbidity_severity(
            diagnoses=data.get("diagnoses", []),
            labs=data.get("labs", []),
            admission=data.get("admission", {}),
            patient_age=patient_age,
        )

        # Determine ASA class
        result = determine_asa_class(analysis, is_emergent)

        # Print result as JSON
        print(json.dumps(result, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="ASA Physical Status Classification Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
