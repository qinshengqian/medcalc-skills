import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_result(raw):
    """Parse the result from MCPManager.execute() into a list of record dicts."""
    if raw is None:
        return []

    parsed = None
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            try:
                cleaned = raw.strip()
                parsed = json.loads(cleaned)
            except json.JSONDecodeError:
                return []
    elif isinstance(raw, list):
        parsed = raw
    elif isinstance(raw, dict):
        parsed = [raw]
    else:
        return []

    if not isinstance(parsed, list) or len(parsed) == 0:
        return []

    first = parsed[0]
    if isinstance(first, dict) and 'result' in first:
        inner = first['result']
        if isinstance(inner, list):
            return inner
        elif isinstance(inner, dict):
            return [inner]
        elif isinstance(inner, str):
            try:
                return json.loads(inner) if inner else []
            except json.JSONDecodeError:
                return []
        return []

    return parsed


def safe_get(record, key, default=""):
    """Safely get a value from a dict, treating MISSING/null/None as default."""
    val = record.get(key, default)
    if val is None or val == "MISSING" or val == "null":
        return default
    return val


def is_negated(text, keyword, window=30):
    """Check if ALL occurrences of a keyword in text are preceded by a negation term within a window of characters.
    Returns True only if every occurrence is negated. Respects sentence boundaries (periods).
    """
    idx = text.find(keyword)
    if idx == -1:
        return False  # keyword not found at all
    
    negation_terms = ["no ", "no\n", "not ", "without ", "denies ", "denied ", "negative for ", "-free", "no known "]
    
    all_negated = True
    while idx != -1:
        preceding = text[max(0, idx - window):idx]
        # Check for sentence boundary (period + space) between negation word and keyword
        # If there's a period+space after the negation word, the negation doesn't apply
        is_this_negated = False
        for neg in negation_terms:
            if neg in preceding:
                # Check if there's a sentence boundary after the negation term
                neg_pos = preceding.rfind(neg)
                text_after_neg = preceding[neg_pos + len(neg):]
                if ". " not in text_after_neg and ".\n" not in text_after_neg:
                    is_this_negated = True
                    break
        if not is_this_negated:
            all_negated = False
            break
        idx = text.find(keyword, idx + len(keyword))
    return all_negated


def extract_age_from_text(text):
    """Extract patient age from clinical text."""
    if not text:
        return None
    # Pattern: "XX-year-old" or "XX year old" or "age XX" or "aged XX"
    patterns = [
        r'(\d{1,3})[-\s]year[-\s]old',
        r'age[:\s]+(\d{1,3})',
        r'aged[:\s]+(\d{1,3})',
        r'(\d{1,3})\s+y\.?o\.?',
    ]
    for pat in patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            age = int(match.group(1))
            if 0 < age < 150:
                return age
    return None


async def get_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Get patient demographics
    demo_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT * FROM patient_information WHERE patient_id = '{patient_id}'"}
    )
    demographics = parse_result(demo_raw)

    # 2. Get admission record with document_content for rich data
    admit_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"""SELECT chief_complaints, present_illness, past_medical_history, personal_history, family_history, admission_diagnosis, initial_diagnosis, document_content, accessory_examination, supplementary_diagnosis FROM admission_record WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 3"""}
    )
    admission = parse_result(admit_raw)

    # 3. Get diagnostic records for risk factors
    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT diagnosis_name, diagnosis_class_name, main_flag FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY diagnosis_time DESC LIMIT 20"}
    )
    diagnoses = parse_result(diag_raw)

    # 4. Get troponin lab results
    lab_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"""SELECT test_item_name, test_result, unit, normal_low, normal_high, reference_range, abnormal_flag, report_time FROM laboratory_result WHERE patient_id = '{patient_id}' AND (test_item_name ILIKE '%troponin%' OR test_item_name ILIKE '%hs-cTn%' OR test_item_name ILIKE '%hsTn%' OR test_item_name ILIKE '%cTnI%' OR test_item_name ILIKE '%cTnT%') ORDER BY report_time DESC LIMIT 10"""}
    )
    troponin_results = parse_result(lab_raw)

    # 5. Get ECG examination reports
    ecg_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND (exam_type ILIKE '%ECG%' OR exam_type ILIKE '%electrocardi%' OR exam_item_name ILIKE '%ECG%' OR exam_item_name ILIKE '%electrocardi%' OR exam_findings ILIKE '%ST%') ORDER BY report_time DESC LIMIT 5"""}
    )
    ecg_results = parse_result(ecg_raw)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "admission": admission,
        "diagnoses": diagnoses,
        "troponin": troponin_results,
        "ecg": ecg_results
    }


def calculate_heart_score(data: dict, age_override: int = None) -> dict:
    """Calculate the HEART score from patient data."""
    details = {}

    # Build comprehensive clinical text from all sources
    admission = data.get("admission", [])
    diagnoses = data.get("diagnoses", [])
    ecg_results = data.get("ecg", [])
    troponin_results = data.get("troponin", [])
    demographics = data.get("demographics", [])

    # Collect all text fields from admission record
    all_clinical_text = []
    for adm in admission:
        for key in ["chief_complaints", "present_illness", "past_medical_history",
                    "personal_history", "family_history", "admission_diagnosis",
                    "initial_diagnosis", "document_content", "accessory_examination",
                    "supplementary_diagnosis"]:
            val = safe_get(adm, key)
            if val:
                all_clinical_text.append(str(val))

    # Add diagnostic text (with period separator to prevent negation bleed-over between diagnoses)
    for diag in diagnoses:
        val = safe_get(diag, "diagnosis_name")
        if val:
            all_clinical_text.append(str(val) + ".")

    combined_text = " ".join(all_clinical_text).lower()

    # ========== 1. History (0-2 points) ==========
    history_score = 0
    history_reasoning = ""

    # Get history-specific text
    history_text_parts = []
    for adm in admission:
        for key in ["chief_complaints", "present_illness", "document_content"]:
            val = safe_get(adm, key)
            if val:
                history_text_parts.append(str(val))
    history_text = " ".join(history_text_parts).lower()

    highly_suspicious_keywords = [
        "acute", "chest pain", "chest pressure", "radiat", "diaphoresis",
        "diaphoretic", "dyspnea", "ischemic", "nstemi", "stemi",
        "myocardial infarction"
    ]
    moderately_suspicious_keywords = ["atypical", "non-specific", "possible", "epigastric", "nausea"]
    low_suspicious_keywords = ["sharp", "pleuritic", "positional", "reproducible", "non-cardiac"]

    # Check for negation of suspicious keywords
    highly_count = 0
    highly_matched = []
    for kw in highly_suspicious_keywords:
        if kw in history_text:
            # Check if negated
            idx = history_text.find(kw)
            preceding = history_text[max(0, idx - 20):idx]
            if not any(neg in preceding for neg in ["no ", "not ", "without ", "denies "]):
                highly_count += 1
                highly_matched.append(kw)

    moderately_count = sum(1 for kw in moderately_suspicious_keywords if kw in history_text)
    low_count = sum(1 for kw in low_suspicious_keywords if kw in history_text)

    # Special handling: "not pleuritic" and "not reproducible" are reassuring (exclude from low)
    negated_low = 0
    for kw in ["pleuritic", "reproducible"]:
        if f"not {kw}" in history_text or f"non-{kw}" in history_text:
            negated_low += 1

    if highly_count >= 2:
        history_score = 2
        history_reasoning = f"Highly suspicious history: {', '.join(highly_matched)} — consistent with ACS presentation"
    elif "acute" in history_text and ("chest pain" in history_text or "chest pressure" in history_text):
        history_score = 2
        history_reasoning = "Highly suspicious history: acute chest pain/pressure — consistent with ACS presentation"
    elif "radiat" in history_text and ("chest pain" in history_text or "chest pressure" in history_text):
        history_score = 2
        history_reasoning = "Highly suspicious history: chest pain/pressure with radiation — consistent with ACS"
    elif highly_count >= 1:
        history_score = 2
        history_reasoning = f"Highly suspicious history: {', '.join(highly_matched)}"
    elif moderately_count > 0 and low_count == 0:
        history_score = 1
        history_reasoning = "Moderately suspicious history"
    elif moderately_count > low_count:
        history_score = 1
        history_reasoning = "Moderately suspicious history"
    elif low_count > 0 and highly_count == 0 and moderately_count == 0:
        history_score = 0
        history_reasoning = "Slightly suspicious history"
    else:
        history_score = 0
        history_reasoning = "Slightly suspicious history"

    details["history"] = {"score": history_score, "reasoning": history_reasoning}

    # ========== 2. ECG (0-2 points) ==========
    ecg_score = 0
    ecg_reasoning = ""

    ecg_text_parts = []
    for ecg in ecg_results:
        findings = safe_get(ecg, "exam_findings")
        conclusion = safe_get(ecg, "exam_conclusion")
        if findings:
            ecg_text_parts.append(str(findings))
        if conclusion:
            ecg_text_parts.append(str(conclusion))
    ecg_text = " ".join(ecg_text_parts).lower()

    # Also check document_content for ECG info
    doc_ecg_text = ""
    for adm in admission:
        val = safe_get(adm, "document_content")
        if val:
            doc_ecg_text += " " + str(val).lower()
        val = safe_get(adm, "accessory_examination")
        if val:
            doc_ecg_text += " " + str(val).lower()

    combined_ecg_text = ecg_text + " " + doc_ecg_text

    # First check for explicit negation of ST elevation (e.g., "no ST elevation", "no ST-elevation")
    st_elevation_explicitly_negated = False
    negation_st_elev_patterns = ["no st elevation", "no st-elevation", "no st segment elevation", "no st-segment elevation", "no diagnostic st elevation", "no diagnostic st-elevation", "no diagnostic st-segment elevation", "without diagnostic st elevation", "without diagnostic st-elevation", "without st-elevation criteria", "no st-elevation criteria"]
    for neg_pat in negation_st_elev_patterns:
        if neg_pat in combined_ecg_text:
            st_elevation_explicitly_negated = True
            break

    # Check for ST elevation
    has_st_elevation = False
    st_elev_patterns = ["st elevation", "st-segment elevation", "st segment elevation", "st-elevation"]
    for pat in st_elev_patterns:
        idx = combined_ecg_text.find(pat)
        while idx != -1:
            preceding = combined_ecg_text[max(0, idx - 20):idx]
            # Check for negation (including "non-" prefix as in "non-st-elevation")
            negated = any(neg in preceding for neg in ["no ", "no new", "without", "absent"])
            # Also check if preceded by "non-" (e.g., "non-st-elevation")
            if idx >= 4 and combined_ecg_text[max(0, idx - 4):idx].endswith("non-"):
                negated = True
            # Check if this is a J-point measurement phrase (e.g., "ST elevation at 60 ms after the J point")
            following = combined_ecg_text[idx:idx + 80] if idx + 80 <= len(combined_ecg_text) else combined_ecg_text[idx:]
            is_j_point_measurement = bool(re.search(r'st elevation.{0,30}(\d+\.?\d*)\s*mm.{0,30}measured\s+\d+\s*ms\s+after\s+j[- ]?point|st elevation at \d+ ms after the j point', following, re.IGNORECASE))
            if not negated and not is_j_point_measurement:
                has_st_elevation = True
                break
            idx = combined_ecg_text.find(pat, idx + len(pat))
        if has_st_elevation:
            break

    # If explicit negation found (e.g., "no diagnostic ST-elevation criteria", "no ST elevation"), override even if minimal ST elevation is described in findings
    if st_elevation_explicitly_negated:
        has_st_elevation = False

    # Check for ST depression
    has_st_depression = False
    st_dep_patterns = ["st depression", "st-segment depression", "st segment depression"]
    for pat in st_dep_patterns:
        idx = combined_ecg_text.find(pat)
        while idx != -1:
            preceding = combined_ecg_text[max(0, idx - 50):idx]
            # Check for negation including compound patterns like "no X or Y"
            negated = any(neg in preceding for neg in ["no ", "no new", "without", "absent"])
            if not negated:
                has_st_depression = True
                break
            idx = combined_ecg_text.find(pat, idx + len(pat))
        if has_st_depression:
            break

    # Check for confounders (LBBB, LVH, digoxin) - these cause expected discordant ST changes
    has_confounder = False
    confounder_name = ""
    confounder_keywords = ["left bundle branch block", "lbbb", "left bundle", "left ventricular hypertrophy", "lvh", "digoxin", "digitalis"]
    for kw in confounder_keywords:
        if kw in combined_ecg_text and not is_negated(combined_ecg_text, kw, window=40):
            has_confounder = True
            confounder_name = kw.upper()
            break

    # Check for concordant ST changes suggesting true STEMI even with confounder
    has_concordant_st_elevation = False
    concordant_patterns = ["concordant st elevation", "concordant st-segment elevation"]
    for pat in concordant_patterns:
        idx = combined_ecg_text.find(pat)
        while idx != -1:
            preceding = combined_ecg_text[max(0, idx - 20):idx]
            if not any(neg in preceding for neg in ["no ", "no new", "without", "absent"]):
                has_concordant_st_elevation = True
                break
            idx = combined_ecg_text.find(pat, idx + len(pat))
        if has_concordant_st_elevation:
            break

    # Check for excessive discordant ST elevation (Sgarbossa criterion)
    has_excessive_discordance = False
    excessive_disc_patterns = ["excessive discordance", "st/s ratio", "sgarbossa"]
    for pat in excessive_disc_patterns:
        idx = combined_ecg_text.find(pat)
        while idx != -1:
            preceding = combined_ecg_text[max(0, idx - 30):idx]
            if not any(neg in preceding for neg in ["no ", "no new", "without", "absent", "not "]):
                has_excessive_discordance = True
                break
            idx = combined_ecg_text.find(pat, idx + len(pat))
        if has_excessive_discordance:
            break

    if has_st_elevation:
        if has_confounder and not has_concordant_st_elevation and not has_excessive_discordance:
            ecg_score = 1
            ecg_reasoning = f"Non-specific repolarization disturbance due to {confounder_name}; discordant ST elevation in this context is not diagnostic of acute ischemia = 1 point"
        else:
            ecg_score = 2
            if has_confounder and (has_concordant_st_elevation or has_excessive_discordance):
                ecg_reasoning = "Concordant ST elevation or excessive discordant ST elevation with LBBB — suggests true STEMI; HEART Pathway excludes STEMI; immediate cath lab activation indicated"
            else:
                ecg_reasoning = "ST elevation present on ECG without confounders (note: HEART Pathway excludes STEMI; patient requires immediate cath lab activation)"
    elif has_st_depression:
        if has_confounder:
            ecg_score = 1
            ecg_reasoning = f"Non-specific repolarization disturbance due to {confounder_name}; discordant ST depression in this context is not diagnostic of acute ischemia = 1 point"
        else:
            ecg_score = 2
            ecg_reasoning = "Significant ST depression without confounders (LBBB, LVH, or digoxin effect)"
    elif any(kw in combined_ecg_text for kw in ["non-specific", "nonspecific", "t-wave", "t wave", "abnormal"]):
        ecg_score = 1
        ecg_reasoning = "Non-specific repolarization disturbance"
    elif any(kw in combined_ecg_text for kw in ["lbbb", "left bundle", "lvh", "digoxin"]) and not any(is_negated(combined_ecg_text, kw, window=40) for kw in ["lbbb", "left bundle", "lvh", "digoxin"] if kw in combined_ecg_text):
        ecg_score = 1
        ecg_reasoning = "Non-specific repolarization disturbance or LBBB/LVH/digoxin effect"
    elif "normal" in combined_ecg_text and not has_st_elevation and not has_st_depression:
        ecg_score = 0
        ecg_reasoning = "Normal ECG"
    elif ecg_text.strip():
        ecg_score = 1
        ecg_reasoning = "ECG findings present but not clearly classified - defaulting to non-specific (1 point)"
    else:
        ecg_score = 1
        ecg_reasoning = "Unable to fully classify - defaulting to non-specific (1 point)"

    details["ecg"] = {"score": ecg_score, "reasoning": ecg_reasoning}

    # ========== 3. Age (0-2 points) ==========
    age = age_override
    if age is None:
        # Try birth_date from demographics
        if demographics and len(demographics) > 0:
            birth_date = safe_get(demographics[0], "birth_date")
            if birth_date:
                try:
                    from datetime import date
                    if isinstance(birth_date, str):
                        birth = date.fromisoformat(birth_date)
                    else:
                        birth = birth_date
                    age = (date.today() - birth).days // 365
                except (ValueError, TypeError):
                    pass

        # Try extracting from clinical text
        if age is None:
            age = extract_age_from_text(combined_text)

    if age is not None:
        if age < 45:
            age_score = 0
            age_range = "<45"
        elif age <= 64:
            age_score = 1
            age_range = "45-64"
        else:
            age_score = 2
            age_range = "≥65"
        age_reasoning = f"Age {age}: {age_range}"
    else:
        age_score = 0
        age_reasoning = "Age not available from database"

    details["age"] = {"score": age_score, "reasoning": age_reasoning, "value": age}

    # ========== 4. Risk Factors (0-2 points) ==========
    risk_factor_count = 0
    risk_factors_found = []

    # Build risk factor text from all sources
    risk_text_parts = []
    for adm in admission:
        for key in ["past_medical_history", "personal_history", "family_history",
                    "document_content", "supplementary_diagnosis"]:
            val = safe_get(adm, key)
            if val:
                risk_text_parts.append(str(val))
    for diag in diagnoses:
        val = safe_get(diag, "diagnosis_name")
        if val:
            risk_text_parts.append(str(val) + ".")

    risk_text = " ".join(risk_text_parts).lower()

    # HTN
    htn_match = "hypertension" in risk_text or "htn" in risk_text or "essential (primary) hypertension" in risk_text
    if htn_match and not is_negated(risk_text, "hypertension") and not is_negated(risk_text, "htn"):
        risk_factor_count += 1
        risk_factors_found.append("Hypertension")

    # Hypercholesterolemia
    hyperchol_match = "hypercholesterol" in risk_text or "high cholesterol" in risk_text or "dyslipidemia" in risk_text or "hyperlipidemia" in risk_text
    if hyperchol_match and not is_negated(risk_text, "hypercholesterol") and not is_negated(risk_text, "dyslipidemia") and not is_negated(risk_text, "hyperlipidemia"):
        risk_factor_count += 1
        risk_factors_found.append("Hypercholesterolemia/Hyperlipidemia")

    # Diabetes
    diabetes_match = "diabetes" in risk_text or "diabetic" in risk_text or re.search(r'\bdm\b', risk_text) is not None or "type 2 diabetes" in risk_text
    if diabetes_match and not is_negated(risk_text, "diabetes") and not is_negated(risk_text, "diabetic") and not is_negated(risk_text, "type 2 diabetes"):
        risk_factor_count += 1
        risk_factors_found.append("Diabetes mellitus")

    # Obesity (BMI > 30)
    if "obes" in risk_text or ("bmi" in risk_text and re.search(r'bmi\s*>?\s*3[0-9]', risk_text)):
        risk_factor_count += 1
        risk_factors_found.append("Obesity")

    # Smoking (current or within 3 months)
    if "smok" in risk_text or "tobacco" in risk_text or "nicotine" in risk_text or "cigarette" in risk_text:
        risk_factor_count += 1
        risk_factors_found.append("Smoking")

    # Family history of premature CVD (parent/sibling with CVD before age 65)
    family_cvd_keywords = ["family history", "familial"]
    cvd_keywords = ["cad", "myocardial infarction", " mi ", "heart disease", "cardiovascular", "coronary"]
    has_family_cvd = False
    for fk in family_cvd_keywords:
        if fk in risk_text:
            for ck in cvd_keywords:
                if ck in risk_text:
                    has_family_cvd = True
                    break
            # Also check for specific patterns like "father had MI"
            if " mi " in risk_text or "myocardial infarction" in risk_text or "heart attack" in risk_text or "heart disease" in risk_text:
                has_family_cvd = True
            break

    # Also check for family history in diagnostic records
    if not has_family_cvd:
        for diag in diagnoses:
            diag_name = safe_get(diag, "diagnosis_name").lower()
            diag_class = safe_get(diag, "diagnosis_class_name").lower()
            if "family" in diag_class and ("ischemic" in diag_name or "heart" in diag_name or "coronary" in diag_name or "mi" in diag_name):
                has_family_cvd = True
                break

    if has_family_cvd:
        risk_factor_count += 1
        risk_factors_found.append("Family history of premature CVD")

    # Check for atherosclerotic disease (gives automatic 2 points)
    # NOTE: Only count PRIOR/previous disease, not current event or planned procedures
    has_atherosclerotic_disease = False
    atherosclerotic_keywords = [
        "prior mi", "previous mi", "prior myocardial infarction",
        "previous myocardial infarction", "history of mi",
        "prior pci", "previous pci", "history of pci",
        "prior cabg", "previous cabg", "history of cabg",
        "prior stent", "previous stent", "history of stent",
        "coronary artery bypass", "cva", "tia",
        "transient ischemic", "peripheral arterial disease", "pad",
        "atherosclerotic", "prior coronary", "previous coronary"
    ]
    atherosclerotic_found = ""
    for kw in atherosclerotic_keywords:
        # Use word boundary matching to avoid substring false positives
        # e.g., 'tia' should not match 'subtle', 'cva' should not match 'dcva'
        if re.search(r'\b' + re.escape(kw) + r'\b', risk_text):
            # Check for negation before the keyword
            if not is_negated(risk_text, kw):
                has_atherosclerotic_disease = True
                atherosclerotic_found = kw
                break

    # Also check diagnostic records for prior atherosclerotic disease
    if not has_atherosclerotic_disease:
        for diag in diagnoses:
            diag_name = safe_get(diag, "diagnosis_name").lower()
            if any(kw in diag_name for kw in ["pci", "cabg", "coronary artery bypass", "stent", "peripheral arterial"]):
                has_atherosclerotic_disease = True
                atherosclerotic_found = diag_name
                break

    if has_atherosclerotic_disease:
        risk_score = 2
        risk_reasoning = f"History of atherosclerotic disease ({atherosclerotic_found}) → 2 points. Additional risk factors: {', '.join(risk_factors_found)}"
    elif risk_factor_count >= 3:
        risk_score = 2
        risk_reasoning = f"{risk_factor_count} risk factors ({', '.join(risk_factors_found)}) → ≥3 risk factors = 2 points"
    elif risk_factor_count >= 1:
        risk_score = 1
        risk_reasoning = f"{risk_factor_count} risk factor(s) ({', '.join(risk_factors_found)}) → 1-2 risk factors = 1 point"
    else:
        risk_score = 0
        risk_reasoning = "No known risk factors = 0 points"

    details["risk_factors"] = {
        "score": risk_score,
        "reasoning": risk_reasoning,
        "count": risk_factor_count,
        "factors_found": risk_factors_found,
        "atherosclerotic_disease": has_atherosclerotic_disease
    }

    # ========== 5. Troponin (0-2 points) ==========
    troponin_score = 0
    troponin_reasoning = ""
    repeat_troponin_info = None

    if troponin_results and len(troponin_results) > 0:
        # HEART Pathway uses INITIAL troponin for scoring (last in DESC-ordered list)
        troponin = troponin_results[-1]  # Initial/earliest troponin (ordered DESC, so last = earliest)
        test_result_str = str(safe_get(troponin, "test_result"))
        normal_high = safe_get(troponin, "normal_high")

        try:
            test_result = float(test_result_str)
            if normal_high is not None and normal_high != "":
                normal_high_val = float(normal_high)
                ratio = test_result / normal_high_val if normal_high_val > 0 else float('inf')

                if test_result <= normal_high_val:
                    troponin_score = 0
                    troponin_reasoning = f"Troponin {test_result} ng/L ≤ normal limit ({normal_high_val} ng/L) = 0 points"
                elif ratio <= 3:
                    troponin_score = 1
                    troponin_reasoning = f"Troponin {test_result} ng/L is {ratio:.1f}x normal limit ({normal_high_val} ng/L) = 1 point (1-3x normal)"
                else:
                    troponin_score = 2
                    troponin_reasoning = f"Troponin {test_result} ng/L is {ratio:.1f}x normal limit ({normal_high_val} ng/L) = 2 points (>3x normal)"
            else:
                # Try to extract from document content
                troponin_score = 1
                troponin_reasoning = f"Troponin {test_result} - reference range not fully available, defaulting to 1 point"
        except (ValueError, TypeError):
            # Try to parse from clinical text
            troponin_score = 0
            troponin_reasoning = f"Could not parse troponin value from lab results: '{test_result_str}'"
    else:
        # Try to extract troponin from document content
        troponin_patterns = [
            r'troponin\s*[ti]?\s*:?\s*(\d+\.?\d*)\s*ng/l',
            r'hs-troponin\s*[ti]?\s*:?\s*(\d+\.?\d*)\s*ng/l',
            r'troponin\s*[ti]?\s*(\d+\.?\d*)',
        ]
        troponin_from_text = None
        for pat in troponin_patterns:
            matches = re.findall(pat, combined_text, re.IGNORECASE)
            if matches:
                try:
                    troponin_from_text = float(matches[-1])  # Take the last (most recent) value
                    break
                except ValueError:
                    pass

        if troponin_from_text is not None:
            # Also try to find ULN in text
            uln_match = re.search(r'uln\s*(\d+\.?\d*)', combined_text, re.IGNORECASE)
            if uln_match:
                uln = float(uln_match.group(1))
                ratio = troponin_from_text / uln if uln > 0 else float('inf')
                if troponin_from_text <= uln:
                    troponin_score = 0
                    troponin_reasoning = f"Troponin {troponin_from_text} ng/L ≤ ULN ({uln} ng/L) = 0 points (from clinical text)"
                elif ratio <= 3:
                    troponin_score = 1
                    troponin_reasoning = f"Troponin {troponin_from_text} ng/L is {ratio:.1f}x ULN ({uln} ng/L) = 1 point (from clinical text)"
                else:
                    troponin_score = 2
                    troponin_reasoning = f"Troponin {troponin_from_text} ng/L is {ratio:.1f}x ULN ({uln} ng/L) = 2 points (from clinical text)"
            else:
                troponin_score = 1
                troponin_reasoning = f"Troponin {troponin_from_text} ng/L found in clinical text (reference range unavailable, defaulting to 1 point)"
        else:
            troponin_score = 0
            troponin_reasoning = "No troponin results available"

    # Track repeat troponin for HEART Pathway decision
    if troponin_results and len(troponin_results) >= 2:
        repeat_troponin = troponin_results[0]  # Most recent (ordered DESC)
        initial_troponin = troponin_results[-1]  # Initial/earliest
        try:
            repeat_val = float(safe_get(repeat_troponin, "test_result"))
            initial_val = float(safe_get(initial_troponin, "test_result"))
            normal_high_val = float(safe_get(initial_troponin, "normal_high"))
            repeat_negative = repeat_val <= normal_high_val
            rising = repeat_val > initial_val
            repeat_troponin_info = {
                "initial_value": initial_val,
                "repeat_value": repeat_val,
                "rising": rising,
                "repeat_negative": repeat_negative,
                "normal_high": normal_high_val
            }
        except (ValueError, TypeError):
            repeat_troponin_info = None

    details["troponin"] = {"score": troponin_score, "reasoning": troponin_reasoning, "repeat_troponin": repeat_troponin_info}

    # ========== Total Score ==========
    total_score = history_score + ecg_score + age_score + risk_score + troponin_score

    # Determine pathway recommendation
    early_discharge_eligible = False

    if total_score <= 3:
        risk_category = "Low"
        if repeat_troponin_info is not None:
            if repeat_troponin_info["repeat_negative"]:
                recommendation = f"Low risk (HEART score {total_score}/10) with negative repeat troponin at 3 hours ({repeat_troponin_info['repeat_value']} ≤ {repeat_troponin_info['normal_high']}). Patient is eligible for early discharge with outpatient follow-up within 72 hours."
                early_discharge_eligible = True
            else:
                recommendation = f"Low risk (HEART score {total_score}/10) but repeat troponin at 3 hours is elevated ({repeat_troponin_info['repeat_value']} > {repeat_troponin_info['normal_high']}). Requires admission and further cardiac workup despite low score."
                risk_category = "Low (troponin positive)"
        else:
            recommendation = f"Low risk (HEART score {total_score}/10, 0.9-1.7% 30-day MACE). Repeat troponin at 3 hours; if negative, patient is eligible for early discharge with outpatient follow-up within 72 hours."
    else:
        risk_category = "Intermediate/High"
        troponin_note = ""
        if repeat_troponin_info is not None and repeat_troponin_info["rising"]:
            troponin_note = f" Troponin is rising (initial {repeat_troponin_info['initial_value']} → repeat {repeat_troponin_info['repeat_value']}), which further supports the need for inpatient workup."
        recommendation = f"Intermediate/High risk (HEART score {total_score}/10). Requires admission, serial cardiac biomarkers and EKG, and cardiology consult. Do not discharge without full cardiac workup.{troponin_note}"

    # Special note for true STEMI (non-confounder ST elevation)
    if has_st_elevation and not has_confounder:
        recommendation += " IMPORTANT: ST-segment elevation identified without confounders — HEART Pathway excludes STEMI; immediate cath lab activation per STEMI protocol is indicated."
    elif has_st_elevation and has_confounder and (has_concordant_st_elevation or has_excessive_discordance):
        recommendation += " IMPORTANT: Concordant or excessively discordant ST elevation with LBBB — suggests true STEMI; immediate cath lab activation per STEMI protocol is indicated."

    return {
        "heart_score": total_score,
        "risk_category": risk_category,
        "recommendation": recommendation,
        "early_discharge_eligible": early_discharge_eligible,
        "details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="HEART Pathway for Early Discharge in Acute Chest Pain")
    parser.add_argument("--patient_id", required=True, help="The unique patient identifier")
    parser.add_argument("--age", type=int, default=None, help="Override age if not available in database")
    args = parser.parse_args()

    # Fetch patient data
    data = await get_patient_data(args.patient_id)

    # Calculate HEART score
    result = calculate_heart_score(data, age_override=args.age)

    # Print results
    print("=" * 70)
    print("HEART Pathway for Early Discharge in Acute Chest Pain")
    print("=" * 70)
    print(f"Patient ID: {args.patient_id}")
    print()
    print("COMPONENT SCORING:")
    print(f"  H - History:       {result['details']['history']['score']} points — {result['details']['history']['reasoning']}")
    print(f"  E - ECG:           {result['details']['ecg']['score']} points — {result['details']['ecg']['reasoning']}")
    print(f"  A - Age:           {result['details']['age']['score']} points — {result['details']['age']['reasoning']}")
    print(f"  R - Risk Factors:  {result['details']['risk_factors']['score']} points — {result['details']['risk_factors']['reasoning']}")
    print(f"  T - Troponin:      {result['details']['troponin']['score']} points — {result['details']['troponin']['reasoning']}")
    if result['details']['troponin'].get('repeat_troponin'):
        rt = result['details']['troponin']['repeat_troponin']
        print(f"     Repeat Troponin: {rt['repeat_value']} (initial: {rt['initial_value']}, {'RISING' if rt['rising'] else 'not rising'}, {'NEGATIVE' if rt['repeat_negative'] else 'ELEVATED'})")
    print()
    print(f"TOTAL HEART SCORE: {result['heart_score']} / 10")
    print(f"RISK CATEGORY: {result['risk_category']}")
    print(f"EARLY DISCHARGE ELIGIBLE: {'Yes' if result['early_discharge_eligible'] else 'No'}")
    print(f"RECOMMENDATION: {result['recommendation']}")
    print("=" * 70)

    # Also output JSON for programmatic use
    print()
    print("JSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())