#!/usr/bin/env python3
"""
SLEDAI-2K (Systemic Lupus Erythematosus Disease Activity Index 2000) Calculator

Calculates SLEDAI-2K score for SLE patients based on EHR data including
clinical findings, laboratory results, and examination reports.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def execute_sql(query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result
        # Handle the nested structure: [{'sql_id': 0, 'result': [actual_rows...]}]
        if isinstance(parsed, list):
            if len(parsed) > 0 and isinstance(parsed[0], dict) and 'result' in parsed[0]:
                inner = parsed[0]['result']
                # If inner result is a list of dicts, return it; otherwise empty list
                if isinstance(inner, list):
                    return inner
                else:
                    return []
            return parsed
        return []
    finally:
        await manager.cleanup()


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all relevant patient data from EHR for SLEDAI-2K calculation."""
    
    # Get diagnostic records
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    """
    diagnostics = await execute_sql(diag_query)
    
    # Get laboratory results
    lab_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    """
    labs = await execute_sql(lab_query)
    
    # Get examination reports
    exam_query = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, exam_abnormal_flag
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    """
    exams = await execute_sql(exam_query)
    
    # Get vital signs
    vitals_query = f"""
    SELECT temperature, pulse, heart_rate, breathe, systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC
    LIMIT 5
    """
    vitals = await execute_sql(vitals_query)
    
    # Get admission record for clinical narrative
    admission_query = f"""
    SELECT document_content, chief_complaints, present_illness, past_medical_history,
           physical_examination, accessory_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    """
    admission = await execute_sql(admission_query)
    
    return {
        "diagnostics": diagnostics,
        "labs": labs,
        "exams": exams,
        "vitals": vitals,
        "admission": admission
    }


def parse_numeric(value) -> float:
    """Safely parse a numeric value from various formats."""
    if value is None:
        return None
    try:
        return float(str(value).strip())
    except (ValueError, TypeError):
        return None


def is_finding_present(text: str, keyword_patterns: list, negation_window: int = 200) -> bool:
    """
    Check if any keyword pattern is found in text WITHOUT a preceding negation.
    
    For each keyword match, checks a window of `negation_window` characters 
    before the keyword for negation words (no, without, denies, negative, 
    absent, not, denied, nor).
    
    Also checks for punctuation boundaries (periods, semicolons) that might
    separate a negation from the keyword.
    
    Returns True only if a keyword is found and is NOT negated.
    """
    if not text:
        return False
    text_lower = text.lower()
    for pattern in keyword_patterns:
        for match in re.finditer(pattern.lower(), text_lower):
            start = match.start()
            # Get the context window before the keyword
            context_start = max(0, start - negation_window)
            preceding_text = text_lower[context_start:start]
            # Check for strong sentence boundaries (period + space, semicolon + space)
            # that would separate negation from this keyword
            # Find the last sentence boundary before the keyword
            sentence_boundary = -1
            for boundary_match in re.finditer(r'[.!?]\s+|;\s+', preceding_text):
                sentence_boundary = boundary_match.end()
            # Only consider negation within the same sentence
            same_sentence_preceding = preceding_text[sentence_boundary:] if sentence_boundary >= 0 else preceding_text
            # Check for negation words in the same-sentence context
            negation_found = False
            negation_words = [r'\bno\b', r'\bwithout\b', r'\bdenies?\b', r'\bnegative\b', 
                             r'\babsent\b', r'\bnot\b', r'\bdenied\b', r'\bnor\b',
                             r'\bnormal\b', r'\bnon-?elevated\b', r'\bwithin\b']
            for neg_word in negation_words:
                if re.search(neg_word, same_sentence_preceding):
                    negation_found = True
                    break
            if not negation_found:
                return True  # Found a non-negated keyword
    return False


def is_text_positive(text: str, patterns: list) -> bool:
    """Check if any of the given patterns are found in text without negation."""
    return is_finding_present(text, patterns)


def is_text_negative(text: str, patterns: list) -> bool:
    """Check if text explicitly negates any of the patterns."""
    if not text:
        return False
    text_lower = text.lower()
    for pattern in patterns:
        negation_patterns = [
            rf"no\s+{pattern.lower()}",
            rf"without\s+{pattern.lower()}",
            rf"denies?\s+{pattern.lower()}",
            rf"negative\s+(for\s+)?{pattern.lower()}",
            rf"absent\s+{pattern.lower()}",
        ]
        for neg_pat in negation_patterns:
            if re.search(neg_pat, text_lower):
                return True
    return False


def calculate_sledai2k(data: dict) -> dict:
    """
    Calculate SLEDAI-2K score based on patient data.
    
    Returns a dict with:
    - total_score: int
    - disease_activity: str
    - components: dict of all SLEDAI-2K items with scores
    - details: dict of rationale for each scored item
    """
    
    # Combine all narrative text for clinical analysis
    narrative_parts = []
    for adm in data.get("admission", []):
        for key in ["document_content", "chief_complaints", "present_illness",
                     "past_medical_history", "physical_examination", 
                     "accessory_examination", "admission_diagnosis"]:
            val = adm.get(key, "")
            if val:
                narrative_parts.append(str(val))
    
    for exam in data.get("exams", []):
        for key in ["exam_findings", "exam_conclusion"]:
            val = exam.get(key, "")
            if val:
                narrative_parts.append(str(val))
    
    narrative = " ".join(narrative_parts)
    
    # Build lab lookup
    lab_lookup = {}
    lab_numeric = {}
    lab_refs = {}  # Store reference ranges
    for lab in data.get("labs", []):
        name = lab.get("test_item_name", "").lower()
        # Normalize em dashes and en dashes to regular hyphens for consistent matching
        name = name.replace("\u2013", "-").replace("\u2014", "-")
        result_str = lab.get("test_result", "")
        lab_lookup[name] = result_str
        numeric = parse_numeric(result_str)
        if numeric is not None:
            lab_numeric[name] = numeric
        # Store reference ranges
        normal_low = parse_numeric(lab.get("normal_low"))
        normal_high = parse_numeric(lab.get("normal_high"))
        lab_refs[name] = {"low": normal_low, "high": normal_high}
    
    # Initialize all SLEDAI-2K components
    components = {
        # 8-point items
        "seizure": 0,
        "psychosis": 0,
        "organic_brain_syndrome": 0,
        "visual_disturbance": 0,
        "cranial_nerve_disorder": 0,
        "lupus_headache": 0,
        "cerebrovascular_accident": 0,
        "vasculitis": 0,
        # 4-point items
        "arthritis": 0,
        "myositis": 0,
        "urinary_casts": 0,
        "hematuria": 0,
        "proteinuria": 0,
        "pyuria": 0,
        # 2-point items
        "rash": 0,
        "alopecia": 0,
        "mucosal_ulcers": 0,
        "pleurisy": 0,
        "pericarditis": 0,
        "low_complement": 0,
        "increased_dna_binding": 0,
        # 1-point items
        "fever": 0,
        "thrombocytopenia": 0,
        "leukopenia": 0,
    }
    
    details = {}
    
    # ---- 8-POINT ITEMS ----
    
    # Seizure
    seizure_pos = ["seizure", "convulsion", "epileptic"]
    seizure_neg = ["no seizure", "denies seizure", "no convulsion", "no neurologic", "no neuropsychiatric"]
    if is_text_positive(narrative, seizure_pos) and not is_text_negative(narrative, seizure_pos):
        components["seizure"] = 8
        details["seizure"] = "Seizure documented"
    else:
        details["seizure"] = "No seizure reported"
    
    # Psychosis
    psychosis_pos = ["psychosis", "psychotic", "hallucination", "delusion"]
    if is_text_positive(narrative, psychosis_pos) and not is_text_negative(narrative, psychosis_pos):
        components["psychosis"] = 8
        details["psychosis"] = "Psychosis documented"
    else:
        details["psychosis"] = "No psychosis reported"
    
    # Organic brain syndrome
    obs_pos = ["organic brain syndrome", "altered consciousness", "impaired cognition", "encephalopathy"]
    if is_text_positive(narrative, obs_pos) and not is_text_negative(narrative, obs_pos):
        components["organic_brain_syndrome"] = 8
        details["organic_brain_syndrome"] = "Organic brain syndrome documented"
    else:
        details["organic_brain_syndrome"] = "No organic brain syndrome reported"
    
    # Visual disturbance
    vd_pos = ["visual disturbance", "retinal", "retinopathy", "cotton wool"]
    if is_text_positive(narrative, vd_pos) and not is_text_negative(narrative, vd_pos):
        components["visual_disturbance"] = 8
        details["visual_disturbance"] = "Visual disturbance documented"
    else:
        details["visual_disturbance"] = "No visual disturbance reported"
    
    # Cranial nerve disorder
    cn_pos = ["cranial nerve", "facial palsy", "cranial neuropathy"]
    if is_text_positive(narrative, cn_pos) and not is_text_negative(narrative, cn_pos):
        components["cranial_nerve_disorder"] = 8
        details["cranial_nerve_disorder"] = "Cranial nerve disorder documented"
    else:
        details["cranial_nerve_disorder"] = "No cranial nerve disorder reported"
    
    # Lupus headache
    headache_pos = ["lupus headache", "severe persistent headache"]
    if is_text_positive(narrative, headache_pos) and not is_text_negative(narrative, headache_pos):
        components["lupus_headache"] = 8
        details["lupus_headache"] = "Lupus headache documented"
    else:
        details["lupus_headache"] = "No lupus headache reported"
    
    # CVA
    cva_pos = ["cerebrovascular accident", "stroke", "cva", "cerebral infarct"]
    if is_text_positive(narrative, cva_pos) and not is_text_negative(narrative, cva_pos):
        components["cerebrovascular_accident"] = 8
        details["cerebrovascular_accident"] = "CVA documented"
    else:
        details["cerebrovascular_accident"] = "No CVA reported"
    
    # Vasculitis
    vasculitis_pos = ["vasculitis", "ulceration", "gangrene", "finger infarct", "livedo"]
    vasculitis_neg = ["no vasculitis", "no ulcer", "no skin ulcer"]
    if is_text_positive(narrative, vasculitis_pos) and not is_text_negative(narrative, vasculitis_neg):
        components["vasculitis"] = 8
        details["vasculitis"] = "Vasculitis documented"
    else:
        details["vasculitis"] = "No vasculitis reported"
    
    # ---- 4-POINT ITEMS ----
    
    # Arthritis (≥2 joints with synovitis/effusion)
    arthritis_pos = ["synovitis", "arthritis", "joint swelling", "joint effusion",
                     "swollen joint", "tender joint", "joint pain and swelling"]
    if is_text_positive(narrative, arthritis_pos):
        # SLEDAI-2K requires ≥2 joints with synovitis/effusion
        # Check for explicit swollen/tender joint counts
        sjc_count = None
        tjc_count = None
        # Pattern: "N swollen joint(s)" or "N swollen" before "joint"
        sjc_match = re.search(r'(\d+)\s+swollen\s+joint', narrative, re.IGNORECASE)
        if sjc_match:
            sjc_count = int(sjc_match.group(1))
        tjc_match = re.search(r'(\d+)\s+tender\s+joint', narrative, re.IGNORECASE)
        if tjc_match:
            tjc_count = int(tjc_match.group(1))
        # Also try "tender joints: N" format
        if tjc_count is None:
            tjc_match2 = re.search(r'tender\s+joints?[:\s]*(\d+)', narrative, re.IGNORECASE)
            if tjc_match2:
                tjc_count = int(tjc_match2.group(1))
        if sjc_count is None:
            sjc_match2 = re.search(r'swollen\s+joints?[:\s]*(\d+)', narrative, re.IGNORECASE)
            if sjc_match2:
                sjc_count = int(sjc_match2.group(1))
        
        # Determine if ≥2 joints with synovitis/effusion
        # Synovitis/effusion = swollen joints primarily; tender alone is insufficient
        meets_criteria = False
        if sjc_count is not None and sjc_count >= 2:
            meets_criteria = True
            details["arthritis"] = f"Arthritis documented: {sjc_count} swollen joints (≥2 required)"
        elif sjc_count is not None and sjc_count < 2:
            # Check if combined swollen + tender ≥2 (at least 2 joints involved)
            combined = sjc_count + (tjc_count if tjc_count else 0)
            if combined >= 2:
                # SLEDAI-2K requires synovitis/effusion specifically
                # If only 1 swollen joint but multiple tender, still only 1 joint with synovitis
                details["arthritis"] = f"Joint findings noted but only {sjc_count} swollen joint(s) with synovitis (≥2 required for SLEDAI-2K arthritis)"
                meets_criteria = False
            else:
                details["arthritis"] = f"Joint findings noted but only {sjc_count} swollen joint(s) (≥2 required for SLEDAI-2K arthritis)"
                meets_criteria = False
        else:
            # No explicit count found - look for qualitative indicators of ≥2 joints
            multi_joint_patterns = ["multiple joints", "several joints", "bilateral", "polyarticular",
                                    "both hands", "both knees", "≥2 joints", ">=2 joints",
                                    "2 swollen", "3 swollen", "4 swollen"]
            if is_text_positive(narrative, multi_joint_patterns):
                meets_criteria = True
                details["arthritis"] = "Arthritis documented: multiple joints with synovitis"
            else:
                # Default: if synovitis/arthritis mentioned but no specific count, 
                # note uncertainty but do not score without confirmation of ≥2 joints
                meets_criteria = False
                details["arthritis"] = "Joint findings noted but cannot confirm ≥2 joints with synovitis/effusion for SLEDAI-2K arthritis"
        
        if meets_criteria:
            components["arthritis"] = 4
    else:
        details["arthritis"] = "No arthritis reported"
    
    # Myositis
    myositis_pos = ["myositis", "muscle weakness", "elevated ck", "elevated creatine kinase", "elevated aldolase"]
    if is_text_positive(narrative, myositis_pos) and not is_text_negative(narrative, ["no myositis"]):
        components["myositis"] = 4
        details["myositis"] = "Myositis documented"
    else:
        details["myositis"] = "No myositis reported"
    
    # Urinary casts
    casts_pos = ["urinary cast", "granular cast", "cellular cast", "red cell cast", "rbc cast"]
    if is_text_positive(narrative, casts_pos) and not is_text_negative(narrative, ["no urinary cast", "no cast"]):
        components["urinary_casts"] = 4
        details["urinary_casts"] = "Urinary casts documented"
    else:
        details["urinary_casts"] = "No urinary casts reported"
    
    # Hematuria
    hematuria_pos = ["hematuria", "blood in urine", "rbc in urine"]
    if is_text_positive(narrative, hematuria_pos) and not is_text_negative(narrative, ["no hematuria", "without hematuria"]):
        components["hematuria"] = 4
        details["hematuria"] = "Hematuria documented"
    else:
        details["hematuria"] = "No hematuria reported"
    
    # Proteinuria
    proteinuria_pos = ["proteinuria", "protein in urine", "3+ protein", "nephrotic"]
    if is_text_positive(narrative, proteinuria_pos) and not is_text_negative(narrative, ["no proteinuria", "no significant proteinuria"]):
        # Check lab for quantitative protein
        components["proteinuria"] = 4
        details["proteinuria"] = "Proteinuria documented"
    else:
        details["proteinuria"] = "No proteinuria reported"
    
    # Pyuria
    pyuria_pos = ["pyuria", "wbc in urine", "leukocytes in urine"]
    if is_text_positive(narrative, pyuria_pos) and not is_text_negative(narrative, ["no pyuria"]):
        components["pyuria"] = 4
        details["pyuria"] = "Pyuria documented"
    else:
        details["pyuria"] = "No pyuria reported"
    
    # ---- 2-POINT ITEMS ----
    
    # Rash
    rash_pos = ["rash", "malar rash", "discoid rash", "cutaneous lupus", r"\berythema\b"]
    # Note: 'erythema' uses word boundary to avoid matching 'erythematosus'
    if is_text_positive(narrative, rash_pos) and not is_text_negative(narrative, ["no rash", "denies rash"]):
        components["rash"] = 2
        details["rash"] = "Rash documented"
    else:
        details["rash"] = "No rash reported"
    
    # Alopecia
    alopecia_pos = ["alopecia", "hair loss"]
    if is_text_positive(narrative, alopecia_pos) and not is_text_negative(narrative, ["no alopecia", "no hair loss"]):
        components["alopecia"] = 2
        details["alopecia"] = "Alopecia documented"
    else:
        details["alopecia"] = "No alopecia reported"
    
    # Mucosal ulcers
    ulcer_pos = ["oral ulcer", "nasal ulcer", "mucosal ulcer", "ulceration oral", "ulceration nasal"]
    if is_text_positive(narrative, ulcer_pos) and not is_text_negative(narrative, ["no oral ulcer", "no nasal ulcer", "denies oral", "denies nasal", "no mucosal"]):
        components["mucosal_ulcers"] = 2
        details["mucosal_ulcers"] = "Mucosal ulcers documented"
    else:
        details["mucosal_ulcers"] = "No mucosal ulcers reported"
    
    # Pleurisy
    pleurisy_pos = ["pleurisy", "pleuritic", "pleural effusion", "pleural rub"]
    if is_text_positive(narrative, pleurisy_pos) and not is_text_negative(narrative, ["no pleurisy", "no pleural", "denies chest pain", "denies dyspnea"]):
        components["pleurisy"] = 2
        details["pleurisy"] = "Pleurisy documented"
    else:
        details["pleurisy"] = "No pleurisy reported"
    
    # Pericarditis
    pericarditis_pos = ["pericarditis", "pericardial effusion", "pericardial rub"]
    if is_text_positive(narrative, pericarditis_pos) and not is_text_negative(narrative, ["no pericarditis"]):
        components["pericarditis"] = 2
        details["pericarditis"] = "Pericarditis documented"
    else:
        details["pericarditis"] = "No pericarditis reported"
    
    # Low complement
    comp_low = False
    # Check narrative
    comp_patterns_neg = ["c3/c4 within reference", "complement within reference", "normal complement",
                         "complement normal", "c3 normal", "c4 normal", "c3/c4 normal"]
    comp_patterns_pos = ["low complement", "decreased complement", "decreased c3", "decreased c4",
                         "low c3", "low c4", "reduced complement"]
    if is_text_positive(narrative, comp_patterns_pos):
        comp_low = True
        details["low_complement"] = "Low complement documented in narrative"
    elif is_text_negative(narrative, comp_patterns_neg):
        comp_low = False
        details["low_complement"] = "Complement levels within reference range (documented)"
    else:
        # Check labs - compare numeric values against reference ranges
        comp_lab_found = False
        for name, result in lab_lookup.items():
            if "c3" in name or "complement c3" in name or "c4" in name or "complement c4" in name or "ch50" in name:
                comp_lab_found = True
                if result and result.lower() in ["low", "decreased", "abnormal", "l"]:
                    comp_low = True
                    details["low_complement"] = f"Low complement: {name} = {result}"
                    break
                # Check if result text indicates normal/within reference
                if result and any(kw in result.lower() for kw in ["within reference", "normal", "wnl"]):
                    continue  # This complement component is normal, check others
                # Check numeric value against reference range
                numeric = parse_numeric(result)
                if numeric is not None:
                    refs = lab_refs.get(name, {})
                    ref_low = refs.get("low")
                    if ref_low is not None and numeric < ref_low:
                        comp_low = True
                        details["low_complement"] = f"Low complement: {name} = {numeric} (ref low: {ref_low})"
                        break
        if not comp_low and "low_complement" not in details:
            if comp_lab_found:
                details["low_complement"] = "Complement levels within reference range (lab confirmed)"
            else:
                details["low_complement"] = "No low complement reported"
    
    if comp_low:
        components["low_complement"] = 2
    
    # Increased DNA binding (anti-dsDNA)
    dna_elevated = False
    # Search for anti-dsDNA with flexible name matching
    dsdna_result = ""
    dsdna_key = None
    for name, result in lab_lookup.items():
        if ("dsdna" in name or "ds-dna" in name or "double-stranded" in name or "double stranded" in name) and ("anti" in name or "antibody" in name or "ab" in name):
            dsdna_result = result
            dsdna_key = name
            break
    # Also try direct key
    if not dsdna_result and "anti-dsdna antibody" in lab_lookup:
        dsdna_result = lab_lookup["anti-dsdna antibody"]
        dsdna_key = "anti-dsdna antibody"
    if dsdna_result:
        if str(dsdna_result).lower() in ["negative", "normal", "n", "not detected"]:
            dna_elevated = False
            details["increased_dna_binding"] = f"Anti-dsDNA: {dsdna_result} (not elevated)"
        elif str(dsdna_result).lower() in ["positive", "elevated", "h", "detected", "high"]:
            dna_elevated = True
            details["increased_dna_binding"] = f"Anti-dsDNA: {dsdna_result} (elevated)"
        else:
            # Try numeric - compare against reference range
            numeric = parse_numeric(dsdna_result)
            if numeric is not None:
                # Get reference range for anti-dsDNA using the actual key found
                dsdna_refs = lab_refs.get(dsdna_key, {}) if dsdna_key else {}
                ref_high = dsdna_refs.get("high")
                if ref_high is not None and numeric > ref_high:
                    dna_elevated = True
                    details["increased_dna_binding"] = f"Anti-dsDNA: {dsdna_result} (elevated, ref high: {ref_high})"
                elif ref_high is not None and numeric <= ref_high:
                    dna_elevated = False
                    details["increased_dna_binding"] = f"Anti-dsDNA: {dsdna_result} (within normal range, ref high: {ref_high})"
                else:
                    # No reference range available - cannot determine
                    dna_elevated = False
                    details["increased_dna_binding"] = f"Anti-dsDNA: {dsdna_result} (no reference range available, assuming normal)"
            else:
                details["increased_dna_binding"] = f"Anti-dsDNA: {dsdna_result}"
    else:
        # Check narrative
        dna_pos = ["elevated anti-dsdna", "positive anti-dsdna", "increased dna binding", "high anti-dsdna"]
        dna_neg = ["anti-dsdna negative", "dsdna negative", "negative anti-dsdna"]
        if is_text_positive(narrative, dna_pos):
            dna_elevated = True
            details["increased_dna_binding"] = "Elevated anti-dsDNA documented in narrative"
        elif is_text_negative(narrative, dna_neg):
            dna_elevated = False
            details["increased_dna_binding"] = "Anti-dsDNA negative (documented)"
        else:
            details["increased_dna_binding"] = "No anti-dsDNA data available"
    
    if dna_elevated:
        components["increased_dna_binding"] = 2
    
    # ---- 1-POINT ITEMS ----
    
    # Fever (>38°C)
    fever = False
    # Check vitals
    for v in data.get("vitals", []):
        temp = parse_numeric(v.get("temperature"))
        if temp is not None and temp > 38:
            fever = True
            details["fever"] = f"Fever documented: {temp}°C"
            break
    if not fever:
        # Check narrative
        if is_text_positive(narrative, ["fever", "temperature >38", "temperature 38"]):
            if not is_text_negative(narrative, ["no fever", "denies fever", "afebrile"]):
                fever = True
                details["fever"] = "Fever documented in narrative"
            else:
                details["fever"] = "No fever (afebrile)"
        else:
            details["fever"] = "No fever reported"
    
    if fever:
        components["fever"] = 1
    
    # Thrombocytopenia (<100,000)
    thrombocytopenia = False
    # Check narrative
    if is_text_positive(narrative, ["thrombocytopenia", "low platelet", "decreased platelet"]):
        if not is_text_negative(narrative, ["no thrombocytopenia"]):
            thrombocytopenia = True
            details["thrombocytopenia"] = "Thrombocytopenia documented"
    elif is_text_negative(narrative, ["platelet", "platelets not decreased", "normal platelet"]):
        thrombocytopenia = False
        details["thrombocytopenia"] = "No thrombocytopenia (platelets normal)"
    else:
        # Check labs
        for name, result in lab_lookup.items():
            if "platelet" in name:
                numeric = parse_numeric(result)
                if numeric is not None and numeric < 100:
                    thrombocytopenia = True
                    details["thrombocytopenia"] = f"Thrombocytopenia: platelets = {numeric}"
                    break
        if "thrombocytopenia" not in details:
            details["thrombocytopenia"] = "No thrombocytopenia data available"
    
    if thrombocytopenia:
        components["thrombocytopenia"] = 1
    
    # Leukopenia (WBC <3,000)
    leukopenia = False
    # Check narrative
    if is_text_positive(narrative, ["leukopenia", "low white blood cell", "low wbc", "decreased wbc"]):
        if not is_text_negative(narrative, ["no leukopenia"]):
            leukopenia = True
            details["leukopenia"] = "Leukopenia documented"
    elif is_text_negative(narrative, ["no leukopenia", "leukopenia", "wbc normal", "normal wbc"]):
        leukopenia = False
        details["leukopenia"] = "No leukopenia (documented)"
    else:
        # Check labs - only blood WBC, exclude urinalysis WBC
        for name, result in lab_lookup.items():
            if ("wbc" in name or "white blood cell" in name or "leukocyte" in name) and "urinalysis" not in name and "urine" not in name:
                numeric = parse_numeric(result)
                if numeric is not None and numeric < 3:
                    leukopenia = True
                    details["leukopenia"] = f"Leukopenia: WBC = {numeric}"
                    break
        if "leukopenia" not in details:
            details["leukopenia"] = "No leukopenia data available"
    
    if leukopenia:
        components["leukopenia"] = 1
    
    # Calculate total score
    total_score = sum(components.values())
    
    # Determine disease activity category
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
        "total_score": total_score,
        "disease_activity_category": category,
        "component_scores": components,
        "details": details
    }


async def main(patient_id: str):
    """Main function to calculate SLEDAI-2K for a patient."""
    print(f"=" * 70)
    print(f"SLEDAI-2K Calculation for Patient: {patient_id}")
    print(f"=" * 70)
    
    # Retrieve patient data
    data = await get_patient_data(patient_id)
    
    # Calculate SLEDAI-2K
    result = calculate_sledai2k(data)
    
    # Print results
    print(f"\n--- SLEDAI-2K Component Scores ---")
    print(f"")
    print(f"8-Point Items (Major Organ Involvement):")
    for item in ["seizure", "psychosis", "organic_brain_syndrome", "visual_disturbance",
                 "cranial_nerve_disorder", "lupus_headache", "cerebrovascular_accident", "vasculitis"]:
        label = item.replace("_", " ").title()
        score = result["component_scores"][item]
        print(f"  {label}: {score} pts - {result['details'][item]}")
    
    print(f"")
    print(f"4-Point Items (Renal and Musculoskeletal):")
    for item in ["arthritis", "myositis", "urinary_casts", "hematuria", "proteinuria", "pyuria"]:
        label = item.replace("_", " ").title()
        score = result["component_scores"][item]
        print(f"  {label}: {score} pts - {result['details'][item]}")
    
    print(f"")
    print(f"2-Point Items (Mucocutaneous, Serosal, Immunologic):")
    for item in ["rash", "alopecia", "mucosal_ulcers", "pleurisy", "pericarditis",
                 "low_complement", "increased_dna_binding"]:
        label = item.replace("_", " ").title()
        score = result["component_scores"][item]
        print(f"  {label}: {score} pts - {result['details'][item]}")
    
    print(f"")
    print(f"1-Point Items (Constitutional and Hematologic):")
    for item in ["fever", "thrombocytopenia", "leukopenia"]:
        label = item.replace("_", " ").title()
        score = result["component_scores"][item]
        print(f"  {label}: {score} pts - {result['details'][item]}")
    
    print(f"")
    print(f"--- SUMMARY ---")
    print(f"Total SLEDAI-2K Score: {result['total_score']}")
    print(f"Disease Activity Category: {result['disease_activity_category']}")
    print(f"=" * 70)
    
    # Output JSON for programmatic use
    output = {
        "calculator": "SLEDAI-2K",
        "patient_id": patient_id,
        "sledai_2k_score": result["total_score"],
        "disease_activity_category": result["disease_activity_category"],
        "component_scores": result["component_scores"],
        "details": result["details"]
    }
    print(f"\nJSON OUTPUT:")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SLEDAI-2K Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID for SLEDAI-2K calculation")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
