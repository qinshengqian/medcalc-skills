#!/usr/bin/env python3
"""
APACHE II Score Calculator

Calculates the APACHE II (Acute Physiology and Chronic Health Evaluation II)
score for ICU patients based on their physiological parameters, age, and
chronic health status.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


# ===================== APACHE II SCORING FUNCTIONS =====================

def age_score(age):
    if age is None:
        return 0
    if age < 44:
        return 0
    elif age < 55:
        return 2
    elif age < 65:
        return 3
    elif age < 75:
        return 5
    else:
        return 6


def temperature_score(temp):
    if temp is None:
        return 0
    if temp >= 41:
        return 4
    elif temp >= 39:
        return 3
    elif temp >= 38.5:
        return 1
    elif temp >= 36:
        return 0
    elif temp >= 34:
        return 1
    elif temp >= 32:
        return 2
    elif temp >= 30:
        return 3
    else:
        return 4


def map_score(map_val):
    """Score for Mean Arterial Pressure (mmHg) per APACHE II."""
    if map_val is None:
        return 0
    if map_val >= 160:
        return 4
    elif map_val >= 130:
        return 3
    elif map_val >= 110:
        return 2
    elif map_val >= 70:
        return 0
    elif map_val >= 50:
        return 2
    else:
        return 4


def heart_rate_score(hr):
    if hr is None:
        return 0
    if hr >= 180:
        return 4
    elif hr >= 140:
        return 3
    elif hr >= 110:
        return 2
    elif hr >= 70:
        return 0
    elif hr >= 55:
        return 2
    elif hr >= 40:
        return 3
    else:
        return 4


def respiratory_rate_score(rr):
    if rr is None:
        return 0
    if rr >= 50:
        return 4
    elif rr >= 35:
        return 3
    elif rr >= 25:
        return 1
    elif rr >= 12:
        return 0
    elif rr >= 10:
        return 1
    elif rr >= 6:
        return 2
    else:
        return 4


def oxygenation_score(fio2, pao2, paco2):
    if fio2 is None or pao2 is None:
        return 0
    if fio2 >= 0.5:
        paco2_val = paco2 if paco2 else 40
        pao2_alveolar = fio2 * (760 - 47) - (paco2_val / 0.8)
        a_a_gradient = pao2_alveolar - pao2
        if a_a_gradient >= 500:
            return 4
        elif a_a_gradient >= 350:
            return 3
        elif a_a_gradient >= 200:
            return 2
        else:
            return 0
    else:
        if pao2 < 55:
            return 4
        elif pao2 < 61:
            return 3
        elif pao2 < 71:
            return 1
        elif pao2 < 80:
            return 0
        else:
            return 0


def ph_score(ph):
    if ph is None:
        return 0
    if ph >= 7.7:
        return 4
    elif ph >= 7.6:
        return 3
    elif ph >= 7.5:
        return 1
    elif ph >= 7.33:
        return 0
    elif ph >= 7.25:
        return 2
    elif ph >= 7.15:
        return 3
    else:
        return 4


def sodium_score(na):
    if na is None:
        return 0
    if na >= 180:
        return 4
    elif na >= 160:
        return 3
    elif na >= 155:
        return 2
    elif na >= 150:
        return 1
    elif na >= 130:
        return 0
    elif na >= 120:
        return 2
    elif na >= 111:
        return 3
    else:
        return 4


def potassium_score(k):
    if k is None:
        return 0
    if k >= 7:
        return 4
    elif k >= 6:
        return 3
    elif k >= 5.5:
        return 1
    elif k >= 3.5:
        return 0
    elif k >= 3:
        return 1
    elif k >= 2.5:
        return 2
    else:
        return 4


def creatinine_score(cr, aki_present=False):
    """APACHE II creatinine score. Doubled if acute renal failure present and Cr >= 1.5."""
    if cr is None:
        return 0
    if cr >= 3.5:
        base = 4
    elif cr >= 2.0:
        base = 3
    elif cr >= 1.5:
        base = 2
    elif cr >= 0.6:
        base = 0
    else:
        base = 2
    if aki_present and cr >= 1.5:
        return base * 2
    return base


def hematocrit_score(hct):
    if hct is None:
        return 0
    if hct >= 60:
        return 4
    elif hct >= 50:
        return 2
    elif hct >= 46:
        return 1
    elif hct >= 30:
        return 0
    elif hct >= 20:
        return 2
    else:
        return 4


def wbc_score(wbc):
    if wbc is None:
        return 0
    if wbc >= 40:
        return 4
    elif wbc >= 20:
        return 2
    elif wbc >= 15:
        return 1
    elif wbc >= 3:
        return 0
    elif wbc >= 1:
        return 2
    else:
        return 4


def gcs_points(gcs):
    if gcs is None:
        return 0
    return 15 - gcs


def chronic_health_score(has_chronic_condition, is_postop_elective=False):
    if not has_chronic_condition:
        return 0
    if is_postop_elective:
        return 2
    return 5


def estimate_mortality(apache_score):
    mortality_table = {
        0: 0.04, 1: 0.04, 2: 0.04, 3: 0.04, 4: 0.04,
        5: 0.08, 6: 0.08, 7: 0.08, 8: 0.08,
        9: 0.15, 10: 0.15, 11: 0.15, 12: 0.15,
        13: 0.20, 14: 0.20, 15: 0.20,
        16: 0.25, 17: 0.25, 18: 0.25,
        19: 0.35, 20: 0.35, 21: 0.35,
        22: 0.40, 23: 0.40, 24: 0.40,
        25: 0.50, 26: 0.50, 27: 0.50,
        28: 0.60, 29: 0.60, 30: 0.60,
        31: 0.70, 32: 0.70, 33: 0.70,
        34: 0.80, 35: 0.80,
    }
    if apache_score > 35:
        return 0.90
    return mortality_table.get(apache_score, 0.50)


# ===================== DATA EXTRACTION HELPERS =====================

def parse_numeric(text):
    if text is None:
        return None
    text = str(text).strip()
    if not text:
        return None
    match = re.search(r'[-+]?(?:\d+\.?\d*|\.\d+)', text)
    if match:
        try:
            return float(match.group())
        except ValueError:
            return None
    return None


def parse_mcp_result(result):
    """Parse MCP execute result into a list of row dicts.
    
    The MCP execute returns a JSON string like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}]}]
    We need to extract the 'result' key from the first element.
    """
    if result is None:
        return []
    
    # If string, parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    
    # If list, get first element (the sql result wrapper)
    if isinstance(result, list):
        if len(result) == 0:
            return []
        first = result[0]
        if isinstance(first, dict) and 'result' in first:
            inner = first['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    pass
            if isinstance(inner, list):
                return inner
            return [inner] if inner else []
        return result
    
    # If dict with 'result' key
    if isinstance(result, dict):
        if 'result' in result:
            inner = result['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    pass
            if isinstance(inner, list):
                return inner
            return [inner] if inner else []
        return [result]
    
    return []


def check_aki(diagnoses):
    aki_keywords = ['acute kidney injury', 'aki', 'acute renal failure', 'arf',
                    'KDIGO stage 2', 'KDIGO stage 3']
    for diag in diagnoses:
        diag_lower = diag.lower()
        for keyword in aki_keywords:
            if keyword.lower() in diag_lower:
                return True
    return False


def check_chronic_health(past_medical_history, diagnoses):
    """Check for APACHE II qualifying chronic health conditions.
    
    APACHE II chronic health points require SEVERE organ insufficiency:
    - Biopsy-proven cirrhosis with portal hypertension
    - Moderate/severe hepatic failure (Child-Pugh C)
    - NYHA Class IV heart failure
    - Severe COPD (hypercapnia, pulmonary hypertension, cor pulmonale)
    - Chronic dialysis or severe chronic renal failure
    - Severe immunocompromise (leukemia, lymphoma, AIDS, etc.)
    
    Must handle negation (e.g., 'No known immunocompromise').
    """
    # Build text from diagnoses only (PMH handled separately for negation)
    diag_text = ' '.join((d or '').lower() for d in diagnoses)
    pmh_text = (past_medical_history or '').lower()
    
    # Check for explicit negation patterns in PMH
    negation_patterns = [
        r'no\s+(?:known\s+)?severe\s+organ\s+failure',
        r'no\s+(?:known\s+)?immunocompromise',
        r'no\s+(?:known\s+)?immunosuppression',
        r'no\s+(?:known\s+)?chronic\s+(?:renal|kidney|lung|liver|heart)',
        r'no\s+(?:known\s+)?cirrhosis',
        r'no\s+(?:known\s+)?dialysis',
    ]
    has_negation = any(re.search(p, pmh_text) for p in negation_patterns)
    if has_negation:
        # If PMH explicitly negates severe chronic conditions, check only diagnoses
        # (acute diagnoses like AKI don't count as chronic health)
        pass
    
    # Specific chronic health conditions (must be CHRONIC, not acute)
    chronic_keywords = [
        'biopsy-proven cirrhosis', 'portal hypertension',
        'child-pugh class c', 'child-pugh c',
        'nyha class iv', 'nyha iv', 'class iv heart failure',
        'severe copd', 'cor pulmonale',
        'chronic dialysis', 'end-stage renal', 'esrd',
        'chronic renal failure', 'chronic kidney disease stage [45]',
        'hiv/aids', 'aids',
        'leukemia', 'lymphoma', 'multiple myeloma',
        'metastatic cancer', 'metastatic carcinoma',
        'immunocompromised state', 'immunosuppressed state',
        'on immunosuppression', 'immunosuppressive therapy',
        'chronic obstructive pulmonary disease',
    ]
    
    # Check only in diagnoses (not PMH which may have negation)
    for keyword in chronic_keywords:
        if re.search(keyword, diag_text):
            return True
    
    # Also check PMH but skip if explicitly negated
    if not has_negation:
        for keyword in chronic_keywords:
            if re.search(keyword, pmh_text):
                return True
    
    return False


# ===================== MAIN CALCULATION =====================

async def calculate_apache_ii(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ---- Get patient demographics (age) ----
        raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, visit_id, patient_age, patient_age_unit, admission_time, admission_way, admission_dept_name, current_ward_name, major_diagnosis FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1"
            }
        )
        visit_rows = parse_mcp_result(raw)
        visit_info = visit_rows[0] if visit_rows else None

        if not visit_info:
            print(f"No visit data found for patient {patient_id}")
            return None

        age = visit_info.get('patient_age')
        admission_way = visit_info.get('admission_way', '')
        visit_id = visit_info.get('visit_id')

        # ---- Get vital signs ----
        raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT temperature, pulse, heart_rate, breathe, systolic_pressure, diastolic_pressure FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 20"
            }
        )
        vs_rows = parse_mcp_result(raw)

        temperature = None
        heart_rate_val = None
        respiratory_rate_val = None
        map_val = None  # Mean Arterial Pressure

        for vs in vs_rows:
            temp_val = parse_numeric(vs.get('temperature'))
            if temp_val is not None:
                if temperature is None or abs(temp_val - 37) > abs(temperature - 37):
                    temperature = temp_val

            hr_val = parse_numeric(vs.get('heart_rate')) or parse_numeric(vs.get('pulse'))
            if hr_val is not None:
                if heart_rate_val is None or hr_val > heart_rate_val:
                    heart_rate_val = hr_val

            rr_val = parse_numeric(vs.get('breathe'))
            if rr_val is not None:
                if respiratory_rate_val is None or rr_val > respiratory_rate_val:
                    respiratory_rate_val = rr_val

            # Calculate MAP from systolic and diastolic: MAP = DBP + (SBP-DBP)/3
            sbp_val = parse_numeric(vs.get('systolic_pressure'))
            dbp_val = parse_numeric(vs.get('diastolic_pressure'))
            if sbp_val is not None and dbp_val is not None:
                calculated_map = dbp_val + (sbp_val - dbp_val) / 3.0
                if map_val is None or calculated_map < map_val:
                    map_val = calculated_map
            elif sbp_val is not None:
                # If only SBP available, estimate MAP ≈ 2/3 * SBP
                # This is a rough clinical approximation when DBP is unavailable
                estimated_map = sbp_val * 2.0 / 3.0
                if map_val is None or estimated_map < map_val:
                    map_val = estimated_map

        # ---- Get laboratory results ----
        raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT test_item_name, test_result, unit, report_time FROM laboratory_result WHERE patient_id = '{patient_id}' ORDER BY report_time DESC LIMIT 100"
            }
        )
        lab_rows = parse_mcp_result(raw)

        # Collect all values for each lab parameter (to find worst for APACHE II)
        lab_all_values = {
            'sodium': [], 'potassium': [], 'creatinine': [],
            'hematocrit': [], 'wbc': [], 'ph': [],
            'pao2': [], 'paco2': [], 'fio2': [], 'lactate': []
        }

        lab_name_map = {
            'sodium': ['sodium', 'na+', '血钠', '钠'],
            'potassium': ['potassium', 'k+', '血钾', '钾'],
            'creatinine': ['creatinine', '血肌酐', '肌酐'],
            'hematocrit': ['hematocrit', 'hct', '红细胞比容', '血细胞比容'],
            'wbc': ['white blood cell', 'wbc', '白细胞'],
            'ph': ['ph', 'ph (arterial)', 'ph (venous)', 'ph arterial', 'ph venous', 'ph值', '动脉ph', '静脉ph'],
            'pao2': ['pao2', 'po2', 'po2 (arterial)', 'po2 (venous)', '氧分压'],
            'paco2': ['paco2', 'pco2', 'pco2 (arterial)', 'pco2 (venous)', '二氧化碳分压'],
            'fio2': ['fio2', 'fio2 (setting)', '吸入氧浓度'],
            'lactate': ['lactate', '乳酸'],
        }

        for lab in lab_rows:
            item_name = (lab.get('test_item_name') or '').lower().strip()
            test_result = parse_numeric(lab.get('test_result'))
            if test_result is None:
                continue

            for key, keywords in lab_name_map.items():
                matched = any(kw == item_name or (len(kw) > 2 and kw in item_name) for kw in keywords)
                if matched:
                    # Extra validation for pH values
                    if key == 'ph' and (test_result < 6.5 or test_result > 8.0):
                        continue
                    # Extra validation for FiO2 (should be fraction 0-1)
                    if key == 'fio2' and test_result > 1.0:
                        test_result = test_result / 100.0
                    lab_all_values[key].append(test_result)
                    break

        # ---- Get diagnostic records ----
        raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}'"
            }
        )
        diag_rows = parse_mcp_result(raw)
        diagnoses = [d.get('diagnosis_name', '') for d in diag_rows if d.get('diagnosis_name')]

        # ---- Get admission record (PMH + physical exam for GCS, MAP) ----
        raw = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT past_medical_history, physical_examination, intact_physical_examination FROM admission_record WHERE patient_id = '{patient_id}'"
            }
        )
        pmh_rows = parse_mcp_result(raw)
        past_medical_history = ''
        physical_exam = ''
        if pmh_rows:
            past_medical_history = pmh_rows[0].get('past_medical_history', '') or ''
            physical_exam = pmh_rows[0].get('physical_examination', '') or ''
            # Also check intact_physical_examination if physical_exam is empty
            if not physical_exam:
                physical_exam = pmh_rows[0].get('intact_physical_examination', '') or ''

        # ---- Determine derived values ----
        warnings = []
        aki_present = check_aki(diagnoses)
        has_chronic = check_chronic_health(past_medical_history, diagnoses)
        is_emergency = 'emergency' in (admission_way or '').lower() or '急诊' in (admission_way or '')

        # Note: MAP warning deferred until after physical_exam extraction below

        # Select worst values for APACHE II (worst = highest score)
        # Use score-based selection for parameters where both high and low are abnormal
        sodium_val = max(lab_all_values['sodium'], key=sodium_score) if lab_all_values['sodium'] else None
        potassium_val = max(lab_all_values['potassium'], key=potassium_score) if lab_all_values['potassium'] else None
        creatinine_val = max(lab_all_values['creatinine'], key=lambda x: creatinine_score(x, aki_present)) if lab_all_values['creatinine'] else None
        wbc_val = max(lab_all_values['wbc'], key=wbc_score) if lab_all_values['wbc'] else None
        lactate_val = max(lab_all_values['lactate']) if lab_all_values['lactate'] else None

        # For values where lower is worse (oxygenation) - use score-based
        pao2_val = min(lab_all_values['pao2']) if lab_all_values['pao2'] else None

        # For pH, pick the one furthest from 7.4
        if lab_all_values['ph']:
            ph_val = max(lab_all_values['ph'], key=lambda x: abs(x - 7.4))
        else:
            ph_val = None

        # For PaCO2, pick the one most abnormal (furthest from 40)
        if lab_all_values['paco2']:
            paco2_val = max(lab_all_values['paco2'], key=lambda x: abs(x - 40))
        else:
            paco2_val = None

        # For HCT, use score-based selection
        hematocrit_val = max(lab_all_values['hematocrit'], key=hematocrit_score) if lab_all_values['hematocrit'] else None

        # For FiO2, collect all values from lab results; will also collect from orders below
        fio2_candidates = list(lab_all_values['fio2']) if lab_all_values['fio2'] else []

        # Try to find GCS from examination reports or clinical notes
        gcs = None

        # Check examination reports for GCS
        try:
            raw_exam = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"SELECT exam_findings, exam_conclusion, intact_exam_report, summary_note, comment, medical_history FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY report_time DESC LIMIT 10"
                }
            )
            exam_rows = parse_mcp_result(raw_exam)
            for exam in exam_rows:
                for field in ['exam_findings', 'exam_conclusion', 'intact_exam_report', 'summary_note', 'comment', 'medical_history']:
                    text = exam.get(field, '') or ''
                    # Look for GCS pattern
                    gcs_match = re.search(r'(?:GCS|Glasgow Coma Scale|Glasgow Coma Score)[\s:]*?(\d{1,2})(?:/15)?', text, re.IGNORECASE)
                    if gcs_match:
                        found_gcs = int(gcs_match.group(1))
                        if 3 <= found_gcs <= 15:
                            gcs = found_gcs
                            break
                    # Also look for "GCS X (E#V#M#)" pattern
                    gcs_match2 = re.search(r'GCS\s+(\d{1,2})\s*\(E\d+V\d+M\d+\)', text, re.IGNORECASE)
                    if gcs_match2:
                        found_gcs = int(gcs_match2.group(1))
                        if 3 <= found_gcs <= 15:
                            gcs = found_gcs
                            break
                if gcs is not None:
                    break
        except Exception:
            pass

        # Check admission record for GCS (including physical_examination)
        if gcs is None:
            try:
                raw_adm = await manager.execute(
                    server_name="postgres_executor",
                    tool_name="run_read_only_sql",
                    arguments={
                        "query": f"SELECT chief_complaints, present_illness, physical_examination, intact_physical_examination FROM admission_record WHERE patient_id = '{patient_id}'"
                    }
                )
                adm_rows = parse_mcp_result(raw_adm)
                for adm in adm_rows:
                    for field in ['physical_examination', 'intact_physical_examination', 'chief_complaints', 'present_illness']:
                        text = adm.get(field, '') or ''
                        gcs_match = re.search(r'(?:GCS|Glasgow Coma Scale|Glasgow Coma Score)[\s:]*?(\d{1,2})(?:/15)?', text, re.IGNORECASE)
                        if gcs_match:
                            found_gcs = int(gcs_match.group(1))
                            if 3 <= found_gcs <= 15:
                                gcs = found_gcs
                                break
                    if gcs is not None:
                        break
            except Exception:
                pass

        # Also try to extract MAP from physical_examination if not found in vital signs
        if map_val is None and physical_exam:
            map_patterns = [
                r'map\s*[:=]?\s*(\d+(?:\.\d+)?)\s*mmhg',
                r'mean\s+arterial\s+pressure\s*[:=]?\s*(\d+(?:\.\d+)?)\s*mmhg',
                r'map\s*[:=]?\s*(\d+(?:\.\d+)?)',
            ]
            for pattern in map_patterns:
                match = re.search(pattern, physical_exam, re.IGNORECASE)
                if match:
                    extracted_map = float(match.group(1))
                    if 20 <= extracted_map <= 200:
                        map_val = extracted_map
                        break

        # Add MAP warning if still not found after all extraction attempts
        if map_val is None:
            warnings.append('MAP not found in vital signs or clinical notes — MAP score set to 0 (may underestimate severity). If MAP is known, recalculate manually.')

        # Check vital_signs for GCS (some systems store it there)
        if gcs is None:
            try:
                raw_gcs = await manager.execute(
                    server_name="postgres_executor",
                    tool_name="run_read_only_sql",
                    arguments={
                        "query": f"SELECT consciousness FROM vital_signs WHERE patient_id = '{patient_id}' AND consciousness IS NOT NULL LIMIT 5"
                    }
                )
                gcs_rows = parse_mcp_result(raw_gcs)
                for row in gcs_rows:
                    text = str(row.get('consciousness', '') or '')
                    gcs_match = re.search(r'(\d{1,2})', text)
                    if gcs_match:
                        found_gcs = int(gcs_match.group(1))
                        if 3 <= found_gcs <= 15:
                            gcs = found_gcs
                            break
            except Exception:
                pass

        # If GCS still not found, default to 15 and flag
        gcs_defaulted = False
        if gcs is None:
            gcs = 15
            gcs_defaulted = True
            warnings.append('GCS not found in database — defaulted to 15 (normal). If GCS is abnormal, score underestimates severity. Recalculate with actual GCS.')

        # Try to find ALL FiO2 values from order_inpatient (e.g., mechanical ventilation settings)
        try:
            raw_orders = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"SELECT order_name, order_advice, specification, usage FROM order_inpatient WHERE patient_id = '{patient_id}' AND (order_name ILIKE '%ventilat%' OR order_name ILIKE '%oxygen%' OR order_name ILIKE '%FiO2%' OR order_name ILIKE '%CPAP%' OR order_name ILIKE '%BiPAP%' OR usage ILIKE '%FiO2%' OR usage ILIKE '%fio2%') ORDER BY order_begin_time DESC LIMIT 10"
                }
            )
            order_rows = parse_mcp_result(raw_orders)
            for order in order_rows:
                for field in ['order_advice', 'usage', 'order_name', 'specification']:
                    text = (order.get(field, '') or '')
                    # Look for FiO2 pattern (decimal or percentage)
                    fio2_match = re.search(r'FiO2\s*[=:]?\s*(0\.\d+|\d+%)', text, re.IGNORECASE)
                    if fio2_match:
                        fio2_str = fio2_match.group(1)
                        if '%' in fio2_str:
                            extracted_fio2 = float(fio2_str.replace('%', '')) / 100.0
                        else:
                            extracted_fio2 = float(fio2_str)
                        if 0.21 <= extracted_fio2 <= 1.0:
                            fio2_candidates.append(extracted_fio2)
        except Exception:
            pass

        # Default FiO2 if still not found
        if not fio2_candidates:
            fio2_candidates = [0.21]

        # ===================== CALCULATE APACHE II =====================
        print("=" * 60)
        print("APACHE II Score Calculation")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")
        print(f"Visit ID: {visit_id}")
        print(f"Age: {age} years")
        print(f"Admission Way: {admission_way}")
        print()

        # Age score
        a_score = age_score(age)
        print(f"Age Score: {a_score} (age={age})")

        # APS Components
        t_score = temperature_score(temperature)
        print(f"Temperature Score: {t_score} (T={temperature} C)")

        map_s = map_score(map_val)
        print(f"MAP Score: {map_s} (MAP={map_val} mmHg)")

        hr_s = heart_rate_score(heart_rate_val)
        print(f"Heart Rate Score: {hr_s} (HR={heart_rate_val})")

        rr_s = respiratory_rate_score(respiratory_rate_val)
        print(f"Respiratory Rate Score: {rr_s} (RR={respiratory_rate_val})")

        # Compute worst oxygenation score across all FiO2/PaO2 combinations
        # APACHE II requires using the worst score from all FiO2 settings encountered
        o2_s = 0
        best_fio2_for_score = None
        best_pao2_for_score = None
        if pao2_val is not None:
            for fio2_candidate in fio2_candidates:
                candidate_score = oxygenation_score(fio2_candidate, pao2_val, paco2_val)
                if candidate_score > o2_s:
                    o2_s = candidate_score
                    best_fio2_for_score = fio2_candidate
                    best_pao2_for_score = pao2_val
            if best_fio2_for_score is None:
                best_fio2_for_score = fio2_candidates[0]
                best_pao2_for_score = pao2_val
        else:
            best_fio2_for_score = fio2_candidates[0] if fio2_candidates else None
            best_pao2_for_score = None
        fio2_val = best_fio2_for_score
        print(f"Oxygenation Score: {o2_s} (FiO2={fio2_val}, PaO2={pao2_val}, PaCO2={paco2_val})")

        ph_s = ph_score(ph_val)
        print(f"pH Score: {ph_s} (pH={ph_val})")

        na_s = sodium_score(sodium_val)
        print(f"Sodium Score: {na_s} (Na={sodium_val})")

        k_s = potassium_score(potassium_val)
        print(f"Potassium Score: {k_s} (K={potassium_val})")

        cr_s = creatinine_score(creatinine_val, aki_present)
        print(f"Creatinine Score: {cr_s} (Cr={creatinine_val}, AKI={'Yes' if aki_present else 'No'})")

        hct_s = hematocrit_score(hematocrit_val)
        print(f"Hematocrit Score: {hct_s} (Hct={hematocrit_val})")

        wbc_s = wbc_score(wbc_val)
        print(f"WBC Score: {wbc_s} (WBC={wbc_val})")

        gcs_s = gcs_points(gcs)
        gcs_note = " (DEFAULTED - not found in DB)" if gcs_defaulted else ""
        print(f"GCS Score: {gcs_s} (GCS={gcs}{gcs_note})")

        chronic_s = chronic_health_score(has_chronic, not is_emergency)
        print(f"Chronic Health Score: {chronic_s} (Chronic={'Yes' if has_chronic else 'No'}, Emergency={'Yes' if is_emergency else 'No'})")

        aps = t_score + map_s + hr_s + rr_s + o2_s + ph_s + na_s + k_s + cr_s + hct_s + wbc_s + gcs_s
        total = aps + a_score + chronic_s

        mortality = estimate_mortality(total)

        print(f"\n{'=' * 60}")
        print(f"Acute Physiology Score (APS): {aps}")
        print(f"Age Score: {a_score}")
        print(f"Chronic Health Score: {chronic_s}")
        print(f"{'=' * 60}")
        print(f"APACHE II TOTAL SCORE: {total}")
        print(f"Estimated Hospital Mortality Rate: ~{mortality * 100:.0f}%")
        print(f"{'=' * 60}")

        if warnings:
            print(f"\n⚠ WARNINGS:")
            for w in warnings:
                print(f"  - {w}")

        return {
            "patient_id": patient_id,
            "apache_ii_score": total,
            "aps": aps,
            "age_score": a_score,
            "chronic_health_score": chronic_s,
            "estimated_mortality_rate": mortality,
            "components": {
                "temperature": {"value": temperature, "score": t_score},
                "map": {"value": map_val, "score": map_s},
                "heart_rate": {"value": heart_rate_val, "score": hr_s},
                "respiratory_rate": {"value": respiratory_rate_val, "score": rr_s},
                "oxygenation": {"value": {"fio2": fio2_val, "pao2": pao2_val, "paco2": paco2_val}, "score": o2_s},
                "ph": {"value": ph_val, "score": ph_s},
                "sodium": {"value": sodium_val, "score": na_s},
                "potassium": {"value": potassium_val, "score": k_s},
                "creatinine": {"value": creatinine_val, "score": cr_s, "aki_present": aki_present},
                "hematocrit": {"value": hematocrit_val, "score": hct_s},
                "wbc": {"value": wbc_val, "score": wbc_s},
                "gcs": {"value": gcs, "score": gcs_s, "defaulted": gcs_defaulted},
            },
            "warnings": warnings
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate APACHE II Score for ICU patients")
    parser.add_argument("--patient_id", type=str, required=True, help="The unique patient identifier")
    args = parser.parse_args()

    result = asyncio.run(calculate_apache_ii(args.patient_id))

    if result:
        print(f"\n--- JSON Output ---")
        print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
