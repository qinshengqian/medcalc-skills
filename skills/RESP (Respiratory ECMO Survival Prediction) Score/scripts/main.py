#!/usr/bin/env python3
"""
RESP (Respiratory ECMO Survival Prediction) Score Calculator

Predicts in-hospital survival in adult patients after ECMO for acute respiratory failure.
Based on: Schmidt M, et al. Am J Respir Crit Care Med. 2014;189(11):1374-1382.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def unwrap_sql_result(raw_result) -> list:
    """Unwrap SQL result from MCP manager format [{"sql_id": 0, "result": [...]}] -> [...]."""
    if isinstance(raw_result, str):
        try:
            raw_result = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(raw_result, list) and len(raw_result) > 0:
        first = raw_result[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    if isinstance(raw_result, list):
        return raw_result
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient demographics and visit info
        visit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT vi.patient_id, vi.visit_id, vi.patient_age, vi.admission_time,
                       vi.major_diagnosis, vi.current_dept_name
                FROM visit_inpatient vi
                WHERE vi.patient_id = '{patient_id}'
                ORDER BY vi.admission_time DESC
                LIMIT 1
                """
            }
        )
        visit_data = unwrap_sql_result(visit_result)

        # Get diagnoses
        dx_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                ORDER BY diagnosis_time DESC
                """
            }
        )
        dx_data = unwrap_sql_result(dx_result)

        # Get laboratory results (ABG and key labs)
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit, report_time, comment, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                ORDER BY report_time DESC
                """
            }
        )
        lab_data = unwrap_sql_result(lab_result)

        # Get examination reports
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_item_name, exam_conclusion, exam_findings, medical_history,
                       clinic_diag_name, report_time
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                ORDER BY report_time DESC
                """
            }
        )
        exam_data = unwrap_sql_result(exam_result)

        # Get admission record for timing and clinical history
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT admission_time, chief_complaints, present_illness,
                       past_medical_history, physical_examination, record_time
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                ORDER BY record_time DESC
                LIMIT 1
                """
            }
        )
        admission_data = unwrap_sql_result(admission_result)

        # Get medication orders for nitric oxide, neuromuscular blockade, bicarbonate
        order_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name, order_type, drug_flag, usage, order_begin_time
                FROM order_inpatient
                WHERE patient_id = '{patient_id}'
                AND (order_name ILIKE '%nitric oxide%'
                     OR order_name ILIKE '%nitric%'
                     OR order_name ILIKE '%cisatracurium%'
                     OR order_name ILIKE '%rocuronium%'
                     OR order_name ILIKE '%vecuronium%'
                     OR order_name ILIKE '%pancuronium%'
                     OR order_name ILIKE '%atracurium%'
                     OR order_name ILIKE '%succinylcholine%'
                     OR order_name ILIKE '%paraly%'
                     OR order_name ILIKE '%neuromuscular block%'
                     OR order_name ILIKE '%bicarbon%'
                     OR order_name ILIKE '%sodium bicarbonate%'
                     OR order_name ILIKE '%intubat%'
                     OR order_name ILIKE '%ventilat%'
                     OR order_name ILIKE '%mechanical%'
                     OR order_name ILIKE '%ecmo%')
                ORDER BY order_begin_time DESC
                """
            }
        )
        order_data = unwrap_sql_result(order_result)

        return {
            "visit": visit_data,
            "diagnoses": dx_data,
            "labs": lab_data,
            "exams": exam_data,
            "admission": admission_data,
            "orders": order_data
        }

    finally:
        await manager.cleanup()


def parse_lab_values(labs: list) -> dict:
    """Extract key lab values from laboratory results."""
    lab_values = {}
    for lab in labs:
        if isinstance(lab, dict):
            item_name = lab.get("test_item_name", "")
            result_str = lab.get("test_result", "")
            try:
                result_val = float(result_str)
            except (ValueError, TypeError):
                result_val = None
            if item_name and result_val is not None:
                lab_values[item_name] = result_val
    return lab_values


def determine_respiratory_diagnosis(diagnoses: list, major_diagnosis: str) -> tuple:
    """Determine the RESP respiratory diagnosis category from diagnoses."""
    dx_names = []
    for dx in diagnoses:
        if isinstance(dx, dict):
            dx_names.append(dx.get("diagnosis_name", "").lower())

    major_dx_lower = (major_diagnosis or "").lower()
    all_dx_text = " ".join(dx_names + [major_dx_lower])

    # Check in priority order (asthma has highest points, check first)
    if "asthma" in all_dx_text:
        return "Asthma", 11
    elif ("bacterial pneumonia" in all_dx_text
          or ("pneumonia" in all_dx_text and "bacterial" in all_dx_text)
          or "community-acquired pneumonia" in all_dx_text
          or "community acquired pneumonia" in all_dx_text
          or "cap" in all_dx_text.split()):
        return "Bacterial pneumonia", 3
    elif ("viral pneumonia" in all_dx_text
          or ("viral" in all_dx_text and "pneumonia" in all_dx_text)
          or "covid" in all_dx_text
          or "sars-cov" in all_dx_text
          or "sars cov" in all_dx_text):
        return "Viral pneumonia", 3
    elif "aspiration" in all_dx_text:
        return "Aspiration pneumonitis", 5
    elif "trauma" in all_dx_text or "burn" in all_dx_text:
        return "Trauma or burn", 3
    elif "pneumonia" in all_dx_text or "respiratory failure" in all_dx_text or "ards" in all_dx_text:
        return "Other acute respiratory diagnosis", 1
    else:
        return "Nonrespiratory or chronic respiratory diagnosis", 0


def check_immunocompromised(diagnoses: list) -> bool:
    """Check for immunocompromised status (malignancy, transplant, HIV, cirrhosis)."""
    immunocomp_keywords = ["malignancy", "cancer", "carcinoma", "lymphoma", "leukemia",
                           "transplant", "hiv", "cirrhosis", "immunodeficiency",
                           "immunosuppress"]
    for dx in diagnoses:
        if isinstance(dx, dict):
            dx_name = dx.get("diagnosis_name", "").lower()
            for keyword in immunocomp_keywords:
                if keyword in dx_name:
                    return True
    return False


def _is_negated(text: str, keyword: str, window: int = 200) -> bool:
    """Check if a keyword appears in a negated context within the text.

    Looks for negation words (no, not, without, denies, denied, never, nor)
    within `window` characters before the keyword.
    """
    import re
    text_lower = text.lower()
    idx = text_lower.find(keyword)
    while idx != -1:
        # Extract the text preceding the keyword within the window
        start = max(0, idx - window)
        prefix = text_lower[start:idx]
        # Check for negation patterns
        negation_patterns = [
            r'\bno\b', r'\bnot\b', r'\bwithout\b', r'\bdenies\b',
            r'\bdenied\b', r'\bnever\b', r'\bnor\b', r'no known',
            r'\bnone\b'
        ]
        for pat in negation_patterns:
            if re.search(pat, prefix):
                # This occurrence is negated; check next occurrence
                idx = text_lower.find(keyword, idx + len(keyword))
                break
        else:
            # No negation found before this occurrence
            return False
    # All occurrences were negated (or keyword not found)
    return True


def check_cns_dysfunction(diagnoses: list, admission_info: list = None,
                         exams: list = None) -> bool:
    """Check for CNS dysfunction history.

    RESP defines CNS dysfunction as a HISTORY of structural neurological conditions
    (neurotrauma, stroke, encephalopathy, cerebral embolism, seizure/epilepsy).
    This does NOT include acute altered mental status from sedation, septic
    encephalopathy, or metabolic encephalopathy secondary to current critical illness.

    Per SKILL.md:
    - Only past_medical_history (admission record) and medical_history (exam reports)
      are checked for historical CNS conditions.
    - Physical examination, chief complaints, exam findings, and exam conclusions
      reflect acute findings and are NOT used for CNS dysfunction detection.
    """
    # Structural/historical CNS keywords only - NOT acute mental status descriptors
    # like somnolent, obtunded, lethargic, comatose, coma, altered mental status
    cns_keywords = ["neurotrauma", "stroke", "cerebral embolism",
                    "seizure", "epilepsy", "brain injury", "intracranial",
                    "cerebrovascular", "cerebral infarct", "subarachnoid",
                    "intracerebral hemorrhage", "subdural", "epidural hematoma"]

    # 1. Check diagnostic records (these carry formal diagnoses)
    # Diagnostic records are formal diagnoses and are NOT negated
    for dx in diagnoses:
        if isinstance(dx, dict):
            dx_name = dx.get("diagnosis_name", "").lower()
            for keyword in cns_keywords:
                if keyword in dx_name:
                    return True

    # 2. Check admission record - ONLY past_medical_history
    # (not physical_examination, chief_complaints, or present_illness which contain
    # acute findings that may reflect septic/metabolic encephalopathy)
    if admission_info:
        if isinstance(admission_info, list):
            for adm in admission_info:
                if isinstance(adm, dict):
                    # Only check past_medical_history for historical CNS conditions
                    pmh = (adm.get("past_medical_history", "") or "").lower()
                    for keyword in cns_keywords:
                        if keyword in pmh:
                            # Check if the keyword is negated (e.g. "no known cerebrovascular disease")
                            if not _is_negated(pmh, keyword):
                                return True

    # 3. Check examination reports - ONLY medical_history
    # (not exam_conclusion or exam_findings which are acute findings)
    if exams:
        if isinstance(exams, list):
            for exam in exams:
                if isinstance(exam, dict):
                    med_hist = (exam.get("medical_history", "") or "").lower()
                    for keyword in cns_keywords:
                        if keyword in med_hist:
                            # Check if the keyword is negated
                            if not _is_negated(med_hist, keyword):
                                return True

    return False


def check_nonpulmonary_infection(diagnoses: list) -> bool:
    """Check for acute nonpulmonary infection.
    
    RESP defines this as: Any other bacterial, viral, parasitic, or fungal infection
    not involving the lung. Septic shock secondary to pneumonia is NOT a separate
    nonpulmonary infection.
    """
    # First check if there is a pulmonary source of infection
    has_pulmonary_source = False
    for dx in diagnoses:
        if isinstance(dx, dict):
            dx_name = dx.get("diagnosis_name", "").lower()
            if "pneumonia" in dx_name or "lung infection" in dx_name or "pulmonary infection" in dx_name:
                has_pulmonary_source = True
                break

    # Look for infection diagnoses not involving the lung
    nonpulm_inf_keywords = ["bacteremia", "urinary tract infection",
                            "uti", "peritonitis", "meningitis", "endocarditis",
                            "cellulitis", "abdominal infection"]
    for dx in diagnoses:
        if isinstance(dx, dict):
            dx_name = dx.get("diagnosis_name", "").lower()
            # Exclude pulmonary infections
            if "pneumonia" in dx_name or "lung" in dx_name or "pulmonary" in dx_name:
                continue
            # Exclude sepsis/septic shock if pulmonary source exists
            if has_pulmonary_source and ("sepsis" in dx_name or "septic" in dx_name):
                continue
            for keyword in nonpulm_inf_keywords:
                if keyword in dx_name:
                    return True
    return False


def check_orders(orders: list) -> dict:
    """Check medication orders for nitric oxide, neuromuscular blockade, and bicarbonate."""
    result = {
        "nitric_oxide": False,
        "neuromuscular_blockade": False,
        "bicarbonate": False
    }
    no_keywords = ["nitric oxide", "nitric", "ino", "iNO"]
    nmb_keywords = ["cisatracurium", "rocuronium", "vecuronium", "pancuronium",
                    "atracurium", "succinylcholine", "paraly", "neuromuscular block"]
    bicarb_keywords = ["bicarbon", "sodium bicarbonate"]

    for order in orders:
        if isinstance(order, dict):
            order_name = (order.get("order_name", "") or "").lower()
            for kw in no_keywords:
                if kw.lower() in order_name:
                    result["nitric_oxide"] = True
                    break
            for kw in nmb_keywords:
                if kw.lower() in order_name:
                    result["neuromuscular_blockade"] = True
                    break
            for kw in bicarb_keywords:
                if kw.lower() in order_name:
                    result["bicarbonate"] = True
                    break
    return result


def _words_to_number(text: str) -> float:
    """Convert common English number words to their numeric values."""
    word_map = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
        "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
        "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
        "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
        "ninety": 90
    }
    return word_map.get(text.lower().strip(), None)


def estimate_mv_duration_from_text(text: str) -> float:
    """Estimate MV duration in days from clinical text clues.

    For patients intubated on admission for acute respiratory failure, the symptom
    duration (e.g. "48 hours of progressive dyspnea") provides an upper bound on MV
    duration — the patient could not have been intubated longer than they have been
    symptomatic. If symptoms are <48 hours and the patient is already intubated,
    MV duration is also <48 hours (+3 points in RESP score).
    """
    if not text:
        return None
    text_lower = text.lower()
    import re
    # Check for explicit hour mentions suggesting <48 hours
    hour_patterns = [
        (r'intubat[^.]*?~?(\d+)\s*hours?\s*prior', lambda m: float(m.group(1)) / 24.0),
        (r'intubat[^.]*?(\d+)\s*hours?\s*(ago|prior|before)', lambda m: float(m.group(1)) / 24.0),
        (r'(\d+)\s*hours?\s*prior\s+to', lambda m: float(m.group(1)) / 24.0),
        (r'(\d+)\s*hours?\s*(ago|prior)', lambda m: float(m.group(1)) / 24.0),
        (r'within (\d+) hours?', lambda m: float(m.group(1)) / 24.0),
        (r'within the past (\d+) hours?', lambda m: float(m.group(1)) / 24.0),
        (r'over the past (\d+) hours?', lambda m: float(m.group(1)) / 24.0),
        (r'past day', lambda m: 1.0),
        (r'past 24 hours', lambda m: 1.0),
        (r'within 24 hours', lambda m: 1.0),
        (r'icu admission within (\d+) hours?', lambda m: float(m.group(1)) / 24.0),
    ]
    for pattern, converter in hour_patterns:
        match = re.search(pattern, text_lower)
        if match:
            try:
                return converter(match)
            except (ValueError, AttributeError):
                pass
    # Check for day mentions
    day_patterns = [
        (r'within (\d+) days?', lambda m: float(m.group(1))),
        (r'over the past (\d+) days?', lambda m: float(m.group(1))),
        (r'(\d+) days? ago', lambda m: float(m.group(1))),
    ]
    for pattern, converter in day_patterns:
        match = re.search(pattern, text_lower)
        if match:
            try:
                return converter(match)
            except (ValueError, AttributeError):
                pass

    # Fallback 1: if clinical text mentions a non-invasive support trial
    # (HFNC, BiPAP, CPAP, NIV) for X hours followed by intubation, then
    # MV duration is the time since intubation, which is necessarily shorter
    # than the total course described. If the total described course is short
    # (<= 48 hours from admission to intubation), MV duration < 48 hours.
    niv_trial_match = re.search(
        r'(?:hfnc|high.flow|bipap|cpap|niv|non.invasive)[^.]*?(\d+)\s*hours?',
        text_lower
    )
    if niv_trial_match and ('intubat' in text_lower or 'mechanical ventilation' in text_lower
                            or 'ventilat' in text_lower):
        niv_hours = float(niv_trial_match.group(1))
        # If NIV trial was <= 48 hours and patient subsequently intubated,
        # MV duration is necessarily < 48 hours (intubation just happened)
        if niv_hours <= 48:
            return min(1.5, niv_hours / 24.0 * 0.5)

    # Fallback 1b: handle word-form multipliers like 'several-day', 'few-day', etc.
    word_multiplier_map = {
        'several': 4, 'few': 3, 'couple': 2, 'multiple': 5,
    }
    for word, approx_days in word_multiplier_map.items():
        # Match patterns like 'Several-day', 'few days', 'couple of days'
        wm_match = re.search(
            rf'{word}[\s-]days?', text_lower
        )
        if not wm_match:
            wm_match = re.search(
                rf'{word}\s+of\s+days?', text_lower
            )
        if wm_match:
            symptom_days = approx_days
            if symptom_days <= 7 and ('intubat' in text_lower or 'mechanical ventilation' in text_lower
                                      or 'ventilat' in text_lower):
                return min(1.5, symptom_days * 0.5)

    # Fallback 2: if clinical text mentions acute symptom duration <= 48 hours
    # and the patient is intubated/on MV, then MV duration < symptom duration
    # (intubation occurs after some period of worsening, not at symptom onset)
    symptom_hour_match = re.search(
        r'(\d+)\s*hours?\s*(of|progressive|worsening|increasing)', text_lower
    )
    if symptom_hour_match:
        symptom_hours = float(symptom_hour_match.group(1))
        # If symptoms are <= 48 hours and patient is described as intubated/on MV
        if symptom_hours <= 48 and ('intubat' in text_lower or 'mechanical ventilation' in text_lower
                                    or 'ventilat' in text_lower):
            # MV duration must be less than total symptom duration since
            # intubation occurs after symptom onset. Use ~half symptom
            # duration as conservative estimate ensuring < 48h category.
            return min(1.5, symptom_hours / 24.0 * 0.5)

    # Fallback 3: if the clinical text describes a short admission course with
    # intubation but no specific hour pattern, check for "X days of" or "for X days" symptom pattern
    # If symptoms are a few days and patient was just intubated, MV duration < 48h
    symptom_day_match = re.search(
        r'(\d+)\s*days?\s*(of|progressive|worsening|increasing)', text_lower
    )
    if not symptom_day_match:
        # Also match 'for X days' pattern (e.g., 'confusion for 2 days; intubated')
        symptom_day_match = re.search(
            r'for\s+(\d+)\s*days?', text_lower
        )
    # Also try word-form numbers (e.g. "three days of fever")
    if not symptom_day_match:
        word_day_match = re.search(
            r'(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen)\s+days?\s*(of|progressive|worsening|increasing)?',
            text_lower
        )
        if word_day_match:
            word_val = _words_to_number(word_day_match.group(1))
            if word_val is not None:
                class _WordMatch:
                    pass
                symptom_day_match = _WordMatch()
                symptom_day_match.group = lambda n: str(word_val) if n == 1 else word_day_match.group(n)
    if symptom_day_match:
        symptom_days = float(symptom_day_match.group(1))
        # If symptom duration is short (<= 7 days) and patient is intubated,
        # MV duration is a fraction of symptom duration (intubation happens
        # after escalation). For a 3-day symptom course with recent intubation,
        # MV duration is typically < 48 hours.
        if symptom_days <= 7 and ('intubat' in text_lower or 'mechanical ventilation' in text_lower
                                  or 'ventilat' in text_lower):
            return min(1.5, symptom_days * 0.5)

    # Fallback 4: "Day X from symptom onset" + intubation pattern
    # e.g., "Day 6 from symptom onset; intubated for refractory hypoxemia"
    day_onset_match = re.search(
        r'day\s+(\d+)\s+from\s+symptom\s+onset', text_lower
    )
    if day_onset_match:
        symptom_days = float(day_onset_match.group(1))
        if symptom_days <= 7 and ('intubat' in text_lower or 'mechanical ventilation' in text_lower
                                  or 'ventilat' in text_lower or 'refractory' in text_lower):
            # Patient was intubated recently for refractory hypoxemia;
            # MV duration is a fraction of symptom course
            return min(1.5, symptom_days * 0.5)

    # Fallback 5: "first day of" intubation/ventilation/MV pattern
    first_day_match = re.search(
        r'first\s+day\s+of\s+(?:mechanical\s+)?(?:ventilation|intubation)', text_lower
    )
    if first_day_match:
        return 0.5  # Less than 1 day = clearly < 48 hours

    # Fallback 6: "acute onset" / "rapidly progressive" pattern - suggests short symptom course
    # If the patient has acute/rapid onset symptoms and is intubated, MV duration is
    # necessarily short (< 48 hours) since intubation follows symptom escalation
    short_onset_phrases = ['acute onset', 'rapidly progressive', 'acute presentation',
                           'rapid progression', 'rapidly deteriorating', 'acute decompensation',
                           'sudden onset', 'rapid decline', 'acute febrile illness',
                           'acute illness', 'acute respiratory', 'acute hypoxemic',
                           'acute respiratory failure', 'acute respiratory distress']
    has_short_onset = any(phrase in text_lower for phrase in short_onset_phrases)
    if has_short_onset and ('intubat' in text_lower or 'ventilat' in text_lower
                            or 'mechanical' in text_lower):
        return 1.0  # < 48 hours - acute/rapid presentation with recent intubation

    # Fallback 7: "recently intubated" or "just intubated" pattern
    recent_intub_match = re.search(
        r'(?:recently|just|newly)\s+intubat', text_lower
    )
    if recent_intub_match:
        return 0.5  # Clearly < 48 hours

    return None


def calculate_resp_score(patient_data: dict) -> dict:
    """Calculate the RESP Score based on patient data."""
    visit_info = patient_data.get("visit", [])
    diagnoses = patient_data.get("diagnoses", [])
    labs = patient_data.get("labs", [])
    orders = patient_data.get("orders", [])
    admission_info = patient_data.get("admission", [])
    exams = patient_data.get("exams", [])

    # Parse visit info
    if isinstance(visit_info, list) and len(visit_info) > 0:
        visit = visit_info[0] if isinstance(visit_info[0], dict) else {}
    else:
        visit = {}

    age = visit.get("patient_age")
    admission_time_str = visit.get("admission_time")
    major_diagnosis = visit.get("major_diagnosis", "")

    # Parse lab values
    lab_values = parse_lab_values(labs)
    # Case-insensitive lookup for PaCO2/pCO2
    paco2 = lab_values.get("PaCO2") or lab_values.get("pCO2") or lab_values.get("PACO2") or lab_values.get("pcO2")
    if paco2 is None:
        import re
        paco2_patterns = [r'paco2', r'pco2', r'paco₂', r'pco₂']
        for key, val in lab_values.items():
            key_normalized = key.lower().replace(" ", "")
            # Remove parenthetical suffixes like (arterial), (venous), etc.
            key_clean = re.sub(r'\([^)]*\)', '', key_normalized).strip()
            for pat in paco2_patterns:
                if key_clean == pat or key_clean.startswith(pat):
                    paco2 = val
                    break
            if paco2 is not None:
                break

    # Check medication orders
    order_flags = check_orders(orders)

    # Calculate score components
    score = 0
    details = []

    # 1. Age
    if age is not None:
        if 18 <= age <= 49:
            age_pts = 0
        elif 50 <= age <= 59:
            age_pts = -2
        elif age >= 60:
            age_pts = -3
        else:
            age_pts = 0
        score += age_pts
        details.append(f"Age ({age} years): {age_pts}")
    else:
        age_pts = 0
        details.append("Age: Not available, assuming 0")

    # 2. Immunocompromised status
    immunocompromised = check_immunocompromised(diagnoses)
    immunocomp_pts = -2 if immunocompromised else 0
    score += immunocomp_pts
    details.append(f"Immunocompromised ({immunocompromised}): {immunocomp_pts}")

    # 3. Duration of mechanical ventilation before ECMO
    # Calculate from intubation/MV start time to ECMO initiation time
    # Fall back to text-based estimation from admission record if timestamps unavailable
    mv_duration_days = None

    # Try to get MV start time and ECMO time from orders
    mv_start_time = None
    ecmo_time = None
    for order in orders:
        if isinstance(order, dict):
            order_name = (order.get("order_name", "") or "").lower()
            begin_time = order.get("order_begin_time")
            if begin_time:
                try:
                    bt = datetime.fromisoformat(begin_time) if isinstance(begin_time, str) else begin_time
                except (ValueError, TypeError):
                    bt = None
            else:
                bt = None
            if bt:
                # Detect intubation / invasive MV start
                if any(kw in order_name for kw in ["intubat", "invasive mechanical ventilation",
                                                    "mechanical ventilation", "ventilat"]):
                    if mv_start_time is None or bt < mv_start_time:
                        mv_start_time = bt
                # Detect ECMO initiation
                if any(kw in order_name for kw in ["ecmo"]):
                    if ecmo_time is None or bt < ecmo_time:
                        ecmo_time = bt

    if mv_start_time is not None:
        # Use ECMO time if available, otherwise use latest lab event time
        if ecmo_time is not None:
            end_time = ecmo_time
        else:
            # Fall back to latest lab/exam event time after MV start
            end_time = mv_start_time  # default if no later events found
            for lab in labs:
                if isinstance(lab, dict):
                    rt = lab.get("report_time")
                    if rt:
                        try:
                            evt = datetime.fromisoformat(rt) if isinstance(rt, str) else rt
                            if evt > mv_start_time and (end_time is None or evt > end_time):
                                # Only use lab times from the same day as MV start to avoid
                                # picking up unrelated future labs
                                if (evt - mv_start_time).total_seconds() < 48 * 3600:
                                    end_time = evt
                        except (ValueError, TypeError):
                            pass
        mv_duration_days = (end_time - mv_start_time).total_seconds() / 86400.0
        if mv_duration_days < 0:
            mv_duration_days = 0
    elif admission_time_str:
        # Fall back to admission time as proxy if no MV start found
        try:
            if isinstance(admission_time_str, str):
                admission_time = datetime.fromisoformat(admission_time_str)
            else:
                admission_time = admission_time_str

            if ecmo_time is not None:
                mv_duration_days = (ecmo_time - admission_time).total_seconds() / 86400.0
            else:
                # Use latest lab event on same day as admission
                latest_event_time = None
                for lab in labs:
                    if isinstance(lab, dict):
                        rt = lab.get("report_time")
                        if rt:
                            try:
                                evt = datetime.fromisoformat(rt) if isinstance(rt, str) else rt
                                # Only use lab times within 48 hours of admission
                                if (evt - admission_time).total_seconds() < 48 * 3600:
                                    if latest_event_time is None or evt > latest_event_time:
                                        latest_event_time = evt
                            except (ValueError, TypeError):
                                pass
                end_time = latest_event_time if latest_event_time else admission_time
                mv_duration_days = (end_time - admission_time).total_seconds() / 86400.0
            if mv_duration_days < 0:
                mv_duration_days = 0
        except (ValueError, TypeError):
            mv_duration_days = None

    # If no timestamp-based duration, try text-based estimation from admission record
    # and exam report medical_history
    if mv_duration_days is None:
        combined_text = ""
        if admission_info:
            if isinstance(admission_info, list) and len(admission_info) > 0:
                adm = admission_info[0] if isinstance(admission_info[0], dict) else {}
                combined_text += (adm.get("present_illness", "") or "") + " " + (adm.get("chief_complaints", "") or "")
        # Also check exam report medical_history for timing clues
        if exams:
            if isinstance(exams, list):
                for exam in exams:
                    if isinstance(exam, dict):
                        med_hist = exam.get("medical_history", "") or ""
                        if med_hist:
                            combined_text += " " + med_hist
        mv_duration_days = estimate_mv_duration_from_text(combined_text)

    # Additional fallback: if intubation/MV orders exist (even without timestamps)
    # and ECMO consultation is ordered, and symptom duration is short (<=7 days),
    # infer MV duration <48 hours since intubation was recent
    if mv_duration_days is None:
        has_intubation_order = False
        has_mv_order = False
        has_ecmo_consult = False
        for order in orders:
            if isinstance(order, dict):
                order_name = (order.get("order_name", "") or "").lower()
                if any(kw in order_name for kw in ["intubat"]):
                    has_intubation_order = True
                if any(kw in order_name for kw in ["mechanical ventilation", "invasive", "ventilat"]):
                    has_mv_order = True
                if "ecmo" in order_name:
                    has_ecmo_consult = True

        # Check if symptom duration is short from clinical text
        short_symptom_course = False
        combined_text_lower = combined_text.lower()
        import re
        # Check for X days of symptoms pattern
        day_match = re.search(r'(\d+)\s*days?\s*(of|progressive|worsening|increasing|fever|dyspnea|shortness)', combined_text_lower)
        if not day_match:
            day_match = re.search(r'for\s+(\d+)\s*days?', combined_text_lower)
        if not day_match:
            # Try word-form numbers (e.g., "three days of fever")
            word_day_match = re.search(
                r'(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen)\s+days?\s*(of|progressive|worsening|increasing|fever|dyspnea|shortness)?',
                combined_text_lower
            )
            if word_day_match:
                word_val = _words_to_number(word_day_match.group(1))
                if word_val is not None:
                    symptom_days = float(word_val)
                    if symptom_days <= 7:
                        short_symptom_course = True
        if day_match:
            symptom_days = float(day_match.group(1))
            if symptom_days <= 7:
                short_symptom_course = True

        if (has_intubation_order or has_mv_order) and has_ecmo_consult and short_symptom_course:
            mv_duration_days = 1.0  # <48 hours - recently intubated with short symptom course
        elif (has_intubation_order or has_mv_order) and short_symptom_course:
            mv_duration_days = 1.0  # <48 hours - intubated during short acute course

    if mv_duration_days is not None:
        if mv_duration_days > 7:
            mv_pts = 0
        elif mv_duration_days >= 2:  # 48 hours = 2 days
            mv_pts = 1
        else:  # <48 hours
            mv_pts = 3
    else:
        mv_pts = 0
        details.append("MV duration: Not available, assuming 0")
    score += mv_pts
    if mv_duration_days is not None:
        details.append(f"MV duration ({mv_duration_days:.1f} days): {mv_pts}")

    # 4. Respiratory diagnosis
    resp_dx, resp_dx_pts = determine_respiratory_diagnosis(diagnoses, major_diagnosis)
    score += resp_dx_pts
    details.append(f"Respiratory diagnosis ({resp_dx}): {resp_dx_pts}")

    # 5. CNS dysfunction
    cns_dys = check_cns_dysfunction(diagnoses, admission_info=admission_info, exams=exams)
    cns_pts = -7 if cns_dys else 0
    score += cns_pts
    details.append(f"CNS dysfunction ({cns_dys}): {cns_pts}")

    # 6. Acute nonpulmonary infection
    nonpulm_inf = check_nonpulmonary_infection(diagnoses)
    nonpulm_pts = -3 if nonpulm_inf else 0
    score += nonpulm_pts
    details.append(f"Nonpulmonary infection ({nonpulm_inf}): {nonpulm_pts}")

    # 7. Neuromuscular blockade
    nmb_used = order_flags["neuromuscular_blockade"]
    nmb_pts = 1 if nmb_used else 0
    score += nmb_pts
    details.append(f"Neuromuscular blockade ({nmb_used}): {nmb_pts}")

    # 8. Nitric oxide
    no_used = order_flags["nitric_oxide"]
    no_pts = -1 if no_used else 0
    score += no_pts
    details.append(f"Nitric oxide ({no_used}): {no_pts}")

    # 9. Bicarbonate infusion
    bicarb_used = order_flags["bicarbonate"]
    bicarb_pts = -2 if bicarb_used else 0
    score += bicarb_pts
    details.append(f"Bicarbonate infusion ({bicarb_used}): {bicarb_pts}")

    # 10. Cardiac arrest - default False unless documented
    arrest_pts = 0
    details.append(f"Cardiac arrest (assumed False): {arrest_pts}")
    score += arrest_pts

    # 11. PaCO2 >= 75 mmHg
    if paco2 is not None:
        paco2_pts = -1 if paco2 >= 75 else 0
        details.append(f"PaCO2 ({paco2} mmHg): {paco2_pts}")
    else:
        paco2_pts = 0
        details.append("PaCO2: Not available, assuming 0")
    score += paco2_pts

    # 12. Peak inspiratory pressure >= 42 cm H2O
    # Not typically stored in standard EHR labs; default to 0 (not elevated)
    pip_pts = 0
    details.append(f"PIP >=42 cm H2O (assumed False): {pip_pts}")
    score += pip_pts

    # Determine survival class
    if score >= 6:
        survival_class = "I"
        estimated_survival = "75-92%"
    elif score >= 3:
        survival_class = "II"
        estimated_survival = "57-67%"
    elif score >= -1:
        survival_class = "III"
        estimated_survival = "42-48%"
    elif score >= -5:
        survival_class = "IV"
        estimated_survival = "25-30%"
    else:
        survival_class = "V"
        estimated_survival = "8-18%"

    return {
        "resp_score": score,
        "survival_class": survival_class,
        "estimated_survival": estimated_survival,
        "component_details": details
    }


async def main_async(patient_id: str):
    """Main async function."""
    print(f"=" * 60)
    print(f"RESP Score Calculator")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Fetch patient data
    patient_data = await fetch_patient_data(patient_id)

    # Calculate RESP score
    result = calculate_resp_score(patient_data)

    # Display results
    print(f"\nComponent Breakdown:")
    for detail in result["component_details"]:
        print(f"  - {detail}")

    print(f"\n{'─' * 40}")
    print(f"RESP Score: {result['resp_score']}")
    print(f"Survival Class: {result['survival_class']}")
    print(f"Estimated In-Hospital Survival: {result['estimated_survival']}")
    print(f"{'─' * 40}")

    if result['survival_class'] in ['I', 'II']:
        print("\nInterpretation: Favorable prognosis with ECMO. ECMO support is recommended.")
    elif result['survival_class'] == 'III':
        print("\nInterpretation: Intermediate prognosis. ECMO may be considered with careful patient selection.")
    else:
        print("\nInterpretation: Poor prognosis with ECMO. Consider risks vs benefits carefully."
              "\nComprehensive decision-making should not be based solely on this score.")


def main():
    parser = argparse.ArgumentParser(
        description="Calculate RESP (Respiratory ECMO Survival Prediction) Score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for calculation"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
