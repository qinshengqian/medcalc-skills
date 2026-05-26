#!/usr/bin/env python3
"""
NUTRIC Score Calculator - Nutrition Risk in the Critically Ill

Calculates the NUTRIC/mNUTRIC score for ICU patients to guide
nutrition therapy decisions.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import re
import sys
import json
import argparse
import asyncio
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP SQL query result into a list of row dicts.
    
    MCP returns results in format: [{"sql_id": N, "result": [{...}, ...]}]
    or as a JSON string of the same.
    """
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    
    if isinstance(parsed, list) and len(parsed) > 0:
        # Format: [{"sql_id": N, "result": [...]}]
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"] if isinstance(first["result"], list) else []
        # Maybe it's already a list of rows
        return parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            return parsed["result"] if isinstance(parsed["result"], list) else []
    return []


def parse_clinical_text_for_data(data: dict) -> dict:
    """Parse clinical text fields for vital signs and lab values
    when structured tables are empty.

    Returns a dict with any extracted vitals and lab values.
    """
    extracted = {"labs": {}, "vitals": {}}

    # Combine all text fields
    text_fields = [
        data.get("accessory_examination", ""),
        data.get("present_illness", ""),
        data.get("document_content", ""),
        data.get("admission_diagnosis", ""),
    ]
    combined_text = " ".join([t for t in text_fields if t])

    if not combined_text:
        return extracted

    # Parse vital signs from text
    vital_patterns = {
        "temperature": [
            r'(?:temp|temperature|T)[:\s]*(\d+\.?\d*)\s*°?C?',
            r'(\d+\.?\d*)\s*°?C\s*(?:temp|temperature)',
        ],
        "heart_rate": [
            r'(?:HR|heart rate|pulse)[:\s]*(\d+)',
        ],
        "respiratory_rate": [
            r'(?:RR|resp(?:iratory)?\s*rate)[:\s]*(\d+)',
        ],
        "systolic_bp": [
            r'(?:SBP|systolic(?:\s*BP|\s*blood pressure))[:\s]*(\d+)',
            r'BP[:\s]*(\d+)/(?:\d+)',
            r'blood pressure[:\s]*(\d+)/(?:\d+)',
        ],
        "diastolic_bp": [
            r'(?:DBP|diastolic(?:\s*BP|\s*blood pressure))[:\s]*(\d+)',
            r'BP[:\s]*(?:\d+)/(\d+)',
            r'blood pressure[:\s]*(?:\d+)/(\d+)',
        ],
        "map": [
            r'(?:MAP|mean arterial pressure)[:\s~]*(\d+\.?\d*)\s*mmHg?',
        ],
    }

    for vital_name, patterns in vital_patterns.items():
        for pattern in patterns:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                try:
                    val = float(match.group(1))
                    # Sanity check for temperature (must be in plausible range 30-45°C)
                    if vital_name == "temperature" and (val < 25 or val > 45):
                        continue
                    extracted["vitals"][vital_name] = val
                    break
                except (ValueError, TypeError):
                    pass

    # Parse lab values from text
    lab_patterns = {
        "sodium": [
            r'(?:Na|sodium)[:\s]*(\d+\.?\d*)',
        ],
        "potassium": [
            r'(?:K|potassium)[:\s]*(\d+\.?\d*)',
        ],
        "creatinine": [
            r'(?:Cr|creatinine)[:\s]*(\d+\.?\d*)',
        ],
        "bun": [
            r'(?:BUN|blood urea nitrogen)[:\s]*(\d+\.?\d*)',
        ],
        "glucose": [
            r'(?:glucose|Glu|blood sugar)[:\s]*(\d+\.?\d*)',
        ],
        "wbc": [
            r'(?:WBC|white blood cell count?)[:\s]*(\d+\.?\d*)',
        ],
        "hematocrit": [
            r'(?:Hct|hematocrit)[:\s]*(\d+\.?\d*)',
        ],
        "hemoglobin": [
            r'(?:Hb|hemoglobin|Hgb)[:\s]*(\d+\.?\d*)',
        ],
        "platelet": [
            r'(?:PLT|platelets?)[:\s]*(\d+\.?\d*)',
        ],
        "ph": [
            r'(?:pH)[:\s]*(7\.\d+)',
        ],
        "pao2": [
            r'(?:PaO2|pO2)[:\s]*(\d+\.?\d*)',
        ],
        "bilirubin": [
            r'(?:TBil|total bilirubin|bilirubin)[:\s]*(\d+\.?\d*)',
        ],
        "ast": [
            r'(?:AST|SGOT)[:\s]*(\d+\.?\d*)',
        ],
        "ldh": [
            r'(?:LDH|lactate dehydrogenase)[:\s]*(\d+\.?\d*)',
        ],
        "calcium": [
            r'(?:Ca|calcium)[:\s]*(\d+\.?\d*)',
        ],
        "fio2": [
            r'(?:FiO2|FIO2|Fi O2|inspired oxygen)[:\s]*(\d+\.?\d*)',
            r'(?:FiO2|FIO2)[:\s]+(\d+)%',
        ],
        "paco2": [
            r'(?:PaCO2|pCO2|PCO2)[:\s]*(\d+\.?\d*)',
        ],
    }

    for lab_name, patterns in lab_patterns.items():
        for pattern in patterns:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                try:
                    extracted["labs"][lab_name] = float(match.group(1))
                    break
                except (ValueError, TypeError):
                    pass

    return extracted


def merge_extracted_data(data: dict, extracted: dict) -> dict:
    """Merge text-extracted values into the data dict,
    only filling in values that are missing from structured data."""

    # Merge vitals
    vital_mapping = {
        "temperature": "temperature",
        "heart_rate": "heart_rate",
        "respiratory_rate": "respiratory_rate",
        "systolic_bp": "systolic_bp",
        "diastolic_bp": "diastolic_bp",
        "map": "map",
    }
    for extracted_key, data_key in vital_mapping.items():
        if data.get(data_key) is None and extracted["vitals"].get(extracted_key) is not None:
            data[data_key] = extracted["vitals"][extracted_key]

    # Merge labs
    if "labs" not in data:
        data["labs"] = {}
    for lab_name, lab_value in extracted["labs"].items():
        if lab_name not in data["labs"] or data["labs"][lab_name] is None:
            try:
                data["labs"][lab_name] = float(lab_value)
            except (ValueError, TypeError):
                data["labs"][lab_name] = lab_value

    return data


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all required data from EHR database for NUTRIC score calculation."""
    data = {}

    # 1. Get patient age from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit, admission_time, admission_ward_name
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 1;
            """
        }
    )
    age_rows = parse_mcp_result(age_result)
    if age_rows and len(age_rows) > 0:
        data["age"] = age_rows[0].get("patient_age")
        data["age_unit"] = age_rows[0].get("patient_age_unit", "years")
        data["admission_time"] = age_rows[0].get("admission_time")
        data["admission_ward"] = age_rows[0].get("admission_ward_name", "")

    # 2. Get admission record for APACHE II, SOFA, past medical history
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, accessory_examination, admission_diagnosis,
                   present_illness, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 1;
            """
        }
    )
    adm_rows = parse_mcp_result(adm_result)
    if adm_rows and len(adm_rows) > 0:
        data["past_medical_history"] = adm_rows[0].get("past_medical_history", "")
        data["accessory_examination"] = adm_rows[0].get("accessory_examination", "")
        data["admission_diagnosis"] = adm_rows[0].get("admission_diagnosis", "")
        data["present_illness"] = adm_rows[0].get("present_illness", "")
        data["document_content"] = adm_rows[0].get("document_content", "")

    # 3. Get IL-6 from laboratory results
    il6_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%interleukin%' OR test_item_name ILIKE '%IL-6%' OR test_item_name ILIKE '%IL6%')
            ORDER BY report_time DESC
            LIMIT 1;
            """
        }
    )
    il6_rows = parse_mcp_result(il6_result)
    if il6_rows and len(il6_rows) > 0:
        data["il6_value"] = il6_rows[0].get("test_result")
        data["il6_unit"] = il6_rows[0].get("unit", "")

    # 4. Get days in hospital from vital_signs
    days_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT days_in_hospital, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
            LIMIT 1;
            """
        }
    )
    days_rows = parse_mcp_result(days_result)
    if days_rows and len(days_rows) > 0:
        data["days_in_hospital"] = days_rows[0].get("days_in_hospital")

    # 5. Get diagnostic records for comorbidities
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )
    diag_rows = parse_mcp_result(diag_result)
    data["diagnoses"] = diag_rows if diag_rows else []

    # 6. Get vital signs for APACHE II / SOFA estimation
    # Fetch ALL records and select worst values for severity scoring
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT heart_rate, breathe, temperature,
                   systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time ASC;
            """
        }
    )
    vs_rows = parse_mcp_result(vs_result)
    if vs_rows and len(vs_rows) > 0:
        def extract_numeric(val):
            """Extract numeric value from a string that may contain units."""
            if val is None:
                return None
            if isinstance(val, (int, float)):
                return float(val)
            match = re.search(r'[-+]?[\d]*\.?[\d]+', str(val))
            return float(match.group()) if match else None

        # For APACHE II, use the worst (most abnormal) values
        worst_temp = None  # highest temp is worst for fever
        worst_hr = None    # highest HR is worst for tachycardia
        worst_rr = None    # highest RR is worst
        worst_sbp = None   # lowest SBP is worst for hypotension
        worst_dbp = None   # lowest DBP is worst

        for row in vs_rows:
            t = extract_numeric(row.get("temperature"))
            h = extract_numeric(row.get("heart_rate"))
            r = extract_numeric(row.get("breathe"))
            s = extract_numeric(row.get("systolic_pressure"))
            d = extract_numeric(row.get("diastolic_pressure"))

            if t is not None and (worst_temp is None or t > worst_temp):
                worst_temp = t
            if h is not None and (worst_hr is None or h > worst_hr):
                worst_hr = h
            if r is not None and (worst_rr is None or r > worst_rr):
                worst_rr = r
            if s is not None and (worst_sbp is None or s < worst_sbp):
                worst_sbp = s
            if d is not None and (worst_dbp is None or d < worst_dbp):
                worst_dbp = d

        data["heart_rate"] = worst_hr
        data["respiratory_rate"] = worst_rr
        data["temperature"] = worst_temp
        data["systolic_bp"] = worst_sbp
        data["diastolic_bp"] = worst_dbp

    # 7. Get vasopressor/inotrope orders from order_inpatient (for SOFA CV component)
    vaso_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, specification, once_dose, dose_unit, frequency, usage
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (
                order_name ILIKE '%norepinephrine%' OR order_name ILIKE '%levophed%'
                OR order_name ILIKE '%vasopressor%'
                OR order_name ILIKE '%dopamine%' OR order_name ILIKE '%epinephrine%'
                OR order_name ILIKE '%dobutamine%' OR order_name ILIKE '%phenylephrine%'
                OR order_name ILIKE '%vasopressin%' OR order_name ILIKE '%angiotensin%'
                OR order_name ILIKE '%milrinone%'
            );
            """
        }
    )
    vaso_rows = parse_mcp_result(vaso_result)
    data["vasopressor_orders"] = vaso_rows if vaso_rows else []

    # 8. Get all laboratory results for APACHE II / SOFA estimation
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC;
            """
        }
    )
    lab_rows = parse_mcp_result(lab_result)
    data["labs"] = {}
    if lab_rows:
        for row in lab_rows:
            name = (row.get("test_item_name") or "").strip().lower()
            val = row.get("test_result")
            # Only store the first (most recent) value for each test
            if name in data["labs"]:
                continue
            try:
                data["labs"][name] = float(val)
            except (ValueError, TypeError):
                data["labs"][name] = val

    return data


def extract_severity_scores(data: dict) -> dict:
    """Extract APACHE II and SOFA scores from clinical text."""
    scores = {"apache_ii": None, "sofa": None}

    # Try multiple text fields for severity scores
    text_fields = [
        data.get("accessory_examination", ""),
        data.get("present_illness", ""),
        data.get("document_content", ""),
        data.get("admission_diagnosis", ""),
    ]

    for text in text_fields:
        if not text:
            continue

        if scores["apache_ii"] is None:
            apache_patterns = [
                r'APACHE\s*II\s*(\d+)',
                r'APACHE[\s-]*(?:II|2)\s*[:=]?\s*(\d+)',
            ]
            for pattern in apache_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    val = int(match.group(1))
                    if 0 <= val <= 71:  # APACHE II range 0-71
                        scores["apache_ii"] = val
                        break

        if scores["sofa"] is None:
            sofa_patterns = [
                r'(?:initial\s+)?SOFA\s*(?:score)?\s*(\d+)',
                r'SOFA[\s-]*(?:score)?\s*[:=]?\s*(\d+)',
            ]
            for pattern in sofa_patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    val = int(match.group(1))
                    if 0 <= val <= 24:  # SOFA range 0-24
                        scores["sofa"] = val
                        break

        if scores["apache_ii"] is not None and scores["sofa"] is not None:
            break

    return scores


def estimate_apache_ii(data: dict) -> tuple:
    """Estimate APACHE II score from available vitals and labs.

    APACHE II consists of 3 components:
    - Acute Physiology Score (APS): 12 physiologic variables
    - Age points
    - Chronic Health Points

    Returns (estimated_score, notes_list).
    """
    notes = []
    aps = 0

    # --- APS variables ---
    # Temperature
    temp = data.get("temperature")
    if temp is not None:
        try:
            t = float(temp)
            if t >= 41 or t < 30:
                aps += 4; notes.append(f"Temp {t}°C → 4 pts")
            elif 39 <= t < 41 or 30 <= t < 32:
                aps += 3; notes.append(f"Temp {t}°C → 3 pts")
            elif 38.5 <= t < 39 or 32 <= t < 34:
                aps += 1; notes.append(f"Temp {t}°C → 1 pt")
            else:
                aps += 0; notes.append(f"Temp {t}°C → 0 pts")
        except (ValueError, TypeError):
            notes.append("Temp: not available")
    else:
        notes.append("Temp: not available")

    # Heart Rate
    hr = data.get("heart_rate")
    if hr is not None:
        try:
            h = float(hr)
            if h >= 180 or h < 40:
                aps += 4; notes.append(f"HR {h} → 4 pts")
            elif 140 <= h < 180 or 40 <= h < 55:
                aps += 3; notes.append(f"HR {h} → 3 pts")
            elif 110 <= h < 140 or 55 <= h < 70:
                aps += 2; notes.append(f"HR {h} → 2 pts")
            else:
                aps += 0; notes.append(f"HR {h} → 0 pts")
        except (ValueError, TypeError):
            notes.append("HR: not available")
    else:
        notes.append("HR: not available")

    # Respiratory Rate
    rr = data.get("respiratory_rate")
    if rr is not None:
        try:
            r = float(rr)
            if r >= 50 or r < 6:
                aps += 4; notes.append(f"RR {r} → 4 pts")
            elif 35 <= r < 50:
                aps += 3; notes.append(f"RR {r} → 3 pts")
            elif 25 <= r < 35 or 6 <= r < 10:
                aps += 1; notes.append(f"RR {r} → 1 pt")
            else:
                aps += 0; notes.append(f"RR {r} → 0 pts")
        except (ValueError, TypeError):
            notes.append("RR: not available")
    else:
        notes.append("RR: not available")

    # Mean Arterial Pressure
    sbp = data.get("systolic_bp")
    dbp = data.get("diastolic_bp")
    map_val = None
    if sbp is not None and dbp is not None:
        try:
            s = float(sbp)
            d = float(dbp)
            map_val = (s + 2 * d) / 3
        except (ValueError, TypeError):
            pass
    # Fallback: estimate MAP from SBP alone when DBP unavailable
    if map_val is None and sbp is not None and dbp is None:
        try:
            s = float(sbp)
            # Estimate DBP as ~50% of SBP (common in critically ill on vasopressors)
            d_est = s * 0.5
            map_val = (s + 2 * d_est) / 3
            notes.append(f"MAP: estimated from SBP alone (SBP={s:.0f}, est. DBP={d_est:.0f}) → MAP ≈ {map_val:.0f}")
        except (ValueError, TypeError):
            pass
    # Fallback: use MAP directly from clinical text if available
    if map_val is None and data.get("map") is not None:
        try:
            map_val = float(data["map"])
            notes.append(f"MAP: extracted from clinical text = {map_val}")
        except (ValueError, TypeError):
            pass
    if map_val is not None:
        if map_val < 50 or map_val >= 160:
            aps += 4; notes.append(f"MAP {map_val:.0f} → 4 pts")
        elif 50 <= map_val < 60 or 130 <= map_val < 160:
            aps += 3; notes.append(f"MAP {map_val:.0f} → 3 pts")
        elif 110 <= map_val < 130:
            aps += 2; notes.append(f"MAP {map_val:.0f} → 2 pts")
        elif 70 <= map_val < 110:
            aps += 0; notes.append(f"MAP {map_val:.0f} → 0 pts")
        elif 50 <= map_val < 70:
            aps += 2; notes.append(f"MAP {map_val:.0f} → 2 pts")
        else:
            aps += 0; notes.append(f"MAP {map_val:.0f} → 0 pts")
    else:
        notes.append("MAP: not available")

    # Sodium
    labs = data.get("labs", {})
    na = labs.get("sodium")
    if na is not None:
        try:
            n = float(na)
            if n >= 180 or n < 111:
                aps += 4; notes.append(f"Na {n} → 4 pts")
            elif 160 <= n < 180 or 111 <= n < 120:
                aps += 3; notes.append(f"Na {n} → 3 pts")
            elif 155 <= n < 160 or 120 <= n < 130:
                aps += 2; notes.append(f"Na {n} → 2 pts")
            elif 150 <= n < 155:
                aps += 1; notes.append(f"Na {n} → 1 pt")
            else:
                aps += 0; notes.append(f"Na {n} → 0 pts")
        except (ValueError, TypeError):
            notes.append("Na: not available")
    else:
        notes.append("Na: not available")

    # Potassium
    k = labs.get("potassium")
    if k is not None:
        try:
            kv = float(k)
            if kv >= 7 or kv < 3:
                aps += 4; notes.append(f"K {kv} → 4 pts")
            elif 6 <= kv < 7 or 3 <= kv < 3.5:
                aps += 3; notes.append(f"K {kv} → 3 pts")
            elif 5.5 <= kv < 6:
                aps += 1; notes.append(f"K {kv} → 1 pt")
            else:
                aps += 0; notes.append(f"K {kv} → 0 pts")
        except (ValueError, TypeError):
            notes.append("K: not available")
    else:
        notes.append("K: not available (assume normal → 0 pts)")

    # Creatinine
    cr = labs.get("creatinine") or labs.get("cr")
    if cr is not None:
        try:
            crv = float(cr)
            if crv >= 3.5:
                aps += 4; notes.append(f"Cr {crv} → 4 pts")
            elif 2 <= crv < 3.5:
                aps += 3; notes.append(f"Cr {crv} → 3 pts")
            elif 1.5 <= crv < 2:
                aps += 2; notes.append(f"Cr {crv} → 2 pts")
            elif 0.6 <= crv < 1.5:
                aps += 0; notes.append(f"Cr {crv} → 0 pts")
            else:
                aps += 2; notes.append(f"Cr {crv} → 2 pts")
        except (ValueError, TypeError):
            notes.append("Cr: not available")
    else:
        notes.append("Cr: not available (assume normal → 0 pts)")

    # Hematocrit / Hemoglobin
    hct = labs.get("hematocrit") or labs.get("hct")
    hb = labs.get("hemoglobin") or labs.get("hb")
    if hct is not None:
        try:
            hctv = float(hct)
            if hctv >= 60 or hctv < 20:
                aps += 4; notes.append(f"Hct {hctv} → 4 pts")
            elif 50 <= hctv < 60 or 20 <= hctv < 30:
                aps += 2; notes.append(f"Hct {hctv} → 2 pts")
            elif 46 <= hctv < 50:
                aps += 1; notes.append(f"Hct {hctv} → 1 pt")
            else:
                aps += 0; notes.append(f"Hct {hctv} → 0 pts")
        except (ValueError, TypeError):
            notes.append("Hct: not available")
    elif hb is not None:
        try:
            hbv = float(hb)
            hct_est = hbv * 3  # rough estimate
            if hct_est >= 60 or hct_est < 20:
                aps += 4; notes.append(f"Hb {hbv} (~Hct {hct_est:.0f}) → 4 pts")
            elif 50 <= hct_est < 60 or 20 <= hct_est < 30:
                aps += 2; notes.append(f"Hb {hbv} (~Hct {hct_est:.0f}) → 2 pts")
            elif 46 <= hct_est < 50 or 30 <= hct_est < 40:
                aps += 1; notes.append(f"Hb {hbv} (~Hct {hct_est:.0f}) → 1 pt")
            else:
                aps += 0; notes.append(f"Hb {hbv} (~Hct {hct_est:.0f}) → 0 pts")
        except (ValueError, TypeError):
            notes.append("Hb: not available")
    else:
        notes.append("Hct/Hb: not available (assume normal → 0 pts)")

    # WBC
    wbc = labs.get("wbc") or labs.get("white blood cell") or labs.get("white blood count") or labs.get("white blood cell count")
    # Fuzzy match for WBC keys
    if wbc is None:
        for key in labs:
            if 'wbc' in key.lower() or 'white blood' in key.lower():
                wbc = labs[key]
                break
    if wbc is not None:
        try:
            w = float(wbc)
            if w >= 40 or w < 1:
                aps += 4; notes.append(f"WBC {w} → 4 pts")
            elif 20 <= w < 40 or 1 <= w < 3:
                aps += 2; notes.append(f"WBC {w} → 2 pts")
            elif 15 <= w < 20 or 3 <= w < 5:
                aps += 1; notes.append(f"WBC {w} → 1 pt")
            else:
                aps += 0; notes.append(f"WBC {w} → 0 pts")
        except (ValueError, TypeError):
            notes.append("WBC: not available")
    else:
        notes.append("WBC: not available (assume normal → 0 pts)")

    # Oxygenation: PaO2 or A-a gradient (APACHE II APS variable)
    # When FiO2 >= 0.5, use A-a gradient; otherwise use PaO2
    pao2_val = labs.get("pao2") or labs.get("partial pressure of oxygen")
    # Fuzzy match for PaO2 keys (e.g., 'pao2 (arterial)')
    if pao2_val is None:
        for key in labs:
            if 'pao2' in key.lower() or 'po2' in key.lower():
                pao2_val = labs[key]
                break
    # Search for FiO2 key (may be 'fio2 (at sampling)' etc.)
    fio2_val = labs.get("fio2") or labs.get("fi_o2") or labs.get("inspired oxygen")
    if fio2_val is None:
        for key in labs:
            if 'fio2' in key.lower() or 'fi_o2' in key.lower():
                fio2_val = labs[key]
                break
    paco2_val = labs.get("paco2") or labs.get("partial pressure of carbon dioxide")
    # Fuzzy match for PaCO2 keys (e.g., 'paco2 (arterial)')
    if paco2_val is None:
        for key in labs:
            if 'paco2' in key.lower() or 'pco2' in key.lower():
                paco2_val = labs[key]
                break

    if pao2_val is not None:
        try:
            po2 = float(pao2_val)
            # Determine FiO2 fraction
            fio2_frac = None
            if fio2_val is not None:
                fio2_frac = float(fio2_val)
                if fio2_frac > 1:
                    fio2_frac = fio2_frac / 100.0

            if fio2_frac is not None and fio2_frac >= 0.5:
                # Calculate A-a gradient from raw values when available (more reliable than
                # lab-reported value which may use a different FiO2)
                # Formula: A-aDO2 = FiO2*(760-47) - PaCO2/0.8 - PaO2
                if paco2_val is not None:
                    pco2 = float(paco2_val)
                    aado2 = fio2_frac * 713 - (pco2 / 0.8) - po2
                else:
                    # Fall back to lab-reported A-a gradient if PaCO2 unavailable
                    aado2 = None
                    aado2_lab = labs.get("a-a o2 gradient") or labs.get("a-a gradient") or labs.get("aado2") or labs.get("alveolar-arterial gradient")
                    if aado2_lab is None:
                        for key in labs:
                            if 'a-a' in key.lower() or 'aado2' in key.lower() or 'a-a o2' in key.lower() or 'alveolar' in key.lower():
                                aado2_lab = labs[key]
                                break
                    if aado2_lab is not None:
                        try:
                            aado2 = float(aado2_lab)
                            notes.append(f"A-a gradient: using lab-reported value {aado2} (PaCO2 not available for calculation)")
                        except (ValueError, TypeError):
                            aado2 = None
                    if aado2 is None:
                        pco2 = 40  # assume normal
                        aado2 = fio2_frac * 713 - (pco2 / 0.8) - po2
                        notes.append(f"A-a gradient: using assumed PaCO2=40 for calculation")
                if aado2 >= 500:
                    aps += 4; notes.append(f"A-a gradient {aado2:.0f} (FiO2 {fio2_frac:.0%}, PaO2 {po2}) → 4 pts")
                elif 350 <= aado2 < 500:
                    aps += 3; notes.append(f"A-a gradient {aado2:.0f} (FiO2 {fio2_frac:.0%}, PaO2 {po2}) → 3 pts")
                elif 200 <= aado2 < 350:
                    aps += 2; notes.append(f"A-a gradient {aado2:.0f} (FiO2 {fio2_frac:.0%}, PaO2 {po2}) → 2 pts")
                else:
                    aps += 0; notes.append(f"A-a gradient {aado2:.0f} (FiO2 {fio2_frac:.0%}, PaO2 {po2}) → 0 pts")
            else:
                # FiO2 < 0.5 or unknown: use PaO2 directly
                if po2 < 55:
                    aps += 4; notes.append(f"PaO2 {po2} → 4 pts")
                elif 55 <= po2 < 61:
                    aps += 3; notes.append(f"PaO2 {po2} → 3 pts")
                elif 61 <= po2 < 71:
                    aps += 1; notes.append(f"PaO2 {po2} → 1 pt")
                else:
                    aps += 0; notes.append(f"PaO2 {po2} → 0 pts")
        except (ValueError, TypeError):
            notes.append("Oxygenation: PaO2 not parseable → 0 pts (assume)")
    else:
        notes.append("Oxygenation: PaO2 not available → 0 pts (assume)")

    # Glasgow Coma Scale - estimate from clinical text or default to 15
    gcs = 15
    pmh_text = (data.get("past_medical_history") or "").lower()
    doc_text = (data.get("document_content") or "").lower()
    pi_text = (data.get("present_illness") or "").lower()
    ae_text = (data.get("accessory_examination") or "").lower()
    adm_diag = (data.get("admission_diagnosis") or "").lower()
    diag_text = " ".join([d.get("diagnosis_name", "") for d in data.get("diagnoses", [])]).lower()
    all_clinical_text = pmh_text + " " + doc_text + " " + pi_text + " " + ae_text + " " + adm_diag + " " + diag_text

    if re.search(r'\bgcs\s*[:=]?\s*(\d+)\b', all_clinical_text):
        gcs_match = re.search(r'\bgcs\s*[:=]?\s*(\d+)\b', all_clinical_text)
        gcs = int(gcs_match.group(1))
        notes.append(f"GCS: extracted from text = {gcs}")
    elif any(kw in all_clinical_text for kw in ['comatose', 'unresponsive', 'gcs ≤ 8', 'gcs < 8', 'deeply comatose']):
        gcs = 6
        notes.append(f"GCS: estimated {gcs} (comatose/unresponsive documented)")
    elif any(kw in all_clinical_text for kw in ['somnolent', 'obtunded', 'stupor', 'lethargic']) and 'arousable' in all_clinical_text:
        gcs = 13
        notes.append(f"GCS: estimated {gcs} (somnolent/obtunded but arousable documented)")
    elif any(kw in all_clinical_text for kw in ['somnolent', 'obtunded', 'stupor', 'lethargic']):
        gcs = 11
        notes.append(f"GCS: estimated {gcs} (somnolent/obtunded documented)")
    elif 'confusion' in all_clinical_text or 'encephalopathy' in all_clinical_text:
        gcs = 13
        notes.append(f"GCS: estimated {gcs} (confusion/encephalopathy documented)")
    elif 'altered mental status' in all_clinical_text:
        gcs = 13
        notes.append(f"GCS: estimated {gcs} (altered mental status documented)")
    elif any(kw in all_clinical_text for kw in ['alert and oriented', 'alert & oriented', 'awake and alert', 'neurologically intact']):
        gcs = 15
        notes.append(f"GCS: estimated {gcs} (documented as alert and oriented)")
    elif 'intubat' in all_clinical_text and ('sedat' in all_clinical_text or 'ventilat' in all_clinical_text or 'mechanical ventilation' in all_clinical_text):
        # Check if intubation is for respiratory failure without neurological compromise
        respiratory_reason = any(kw in all_clinical_text for kw in ['respiratory failure', 'hypoxem', 'hypoxia', 'respiratory distress', 'ard'])
        neuro_compromise = any(kw in all_clinical_text for kw in ['comatose', 'unresponsive', 'altered mental', 'encephalopathy', 'somnolent', 'obtunded', 'stupor', 'lethargic', 'confusion', 'decreased consciousness'])
        if respiratory_reason and not neuro_compromise:
            gcs = 15
            notes.append(f"GCS: estimated {gcs} (intubated for respiratory failure without neurological compromise → assumed GCS 15 pre-sedation)")
        else:
            gcs = 6
            notes.append(f"GCS: estimated {gcs} (intubated with sedation/mechanical ventilation → heavily sedated)")
    elif 'intubat' in all_clinical_text:
        respiratory_reason = any(kw in all_clinical_text for kw in ['respiratory failure', 'hypoxem', 'hypoxia', 'respiratory distress', 'ard'])
        neuro_compromise = any(kw in all_clinical_text for kw in ['comatose', 'unresponsive', 'altered mental', 'encephalopathy', 'somnolent', 'obtunded', 'stupor', 'lethargic', 'confusion', 'decreased consciousness'])
        if respiratory_reason and not neuro_compromise:
            gcs = 15
            notes.append(f"GCS: estimated {gcs} (intubated for respiratory failure without neurological compromise → assumed GCS 15 pre-sedation)")
        else:
            gcs = 8
            notes.append(f"GCS: estimated {gcs} (intubated → sedation likely for tolerance)")
    else:
        notes.append(f"GCS: assumed {gcs} (not documented) → 0 pts")

    # Score GCS in APACHE II
    if gcs <= 6:
        aps += 4; notes.append(f"GCS {gcs} → 4 pts")
    elif 7 <= gcs <= 9:
        aps += 3; notes.append(f"GCS {gcs} → 3 pts")
    elif 10 <= gcs <= 12:
        aps += 2; notes.append(f"GCS {gcs} → 2 pts")
    elif 13 <= gcs <= 14:
        aps += 1; notes.append(f"GCS {gcs} → 1 pt")
    else:
        aps += 0; notes.append(f"GCS {gcs} → 0 pts")

    # pH / HCO3 (A-a gradient not available, use pH)
    ph = labs.get("ph")
    if ph is not None:
        try:
            phv = float(ph)
            if phv >= 7.7 or phv < 7.15:
                aps += 4; notes.append(f"pH {phv} → 4 pts")
            elif 7.6 <= phv < 7.7 or 7.15 <= phv < 7.25:
                aps += 3; notes.append(f"pH {phv} → 3 pts")
            elif 7.5 <= phv < 7.6:
                aps += 1; notes.append(f"pH {phv} → 1 pt")
            elif 7.25 <= phv < 7.33:
                aps += 2; notes.append(f"pH {phv} → 2 pts")
            else:
                aps += 0; notes.append(f"pH {phv} → 0 pts")
        except (ValueError, TypeError):
            notes.append("pH: not available (assume normal → 0 pts)")
    else:
        notes.append("pH: not available (assume normal → 0 pts)")

    # Glucose is NOT a standard APACHE II APS variable
    # It is tracked for contextual awareness only
    glu = labs.get("glucose")
    if glu is not None:
        try:
            gv = float(glu)
            notes.append(f"Glucose {gv} mg/dL (contextual; not scored in APACHE II APS)")
        except (ValueError, TypeError):
            pass

    # BUN (not standard APS but informative)
    bun = labs.get("bun") or labs.get("blood urea nitrogen")
    if bun is not None:
        try:
            bunv = float(bun)
            notes.append(f"BUN {bunv} mg/dL (contextual, not directly scored in APS)")
        except (ValueError, TypeError):
            pass

    # Age points
    age = data.get("age")
    age_pts = 0
    if age is not None:
        try:
            a = int(age)
            if a >= 75:
                age_pts = 6
            elif 65 <= a < 75:
                age_pts = 5
            elif 55 <= a < 65:
                age_pts = 3
            elif 45 <= a < 55:
                age_pts = 2
            else:
                age_pts = 0
            notes.append(f"Age {a} → {age_pts} pts")
        except (ValueError, TypeError):
            notes.append("Age: not available")

    # Chronic Health Points (severe organ insufficiency or immunocompromise)
    # Check for conditions from diagnoses/PMH
    chronic_health_pts = 0
    pmh = (data.get("past_medical_history") or "").lower()
    diagnoses = data.get("diagnoses", [])
    diag_text = " ".join([d.get("diagnosis_name", "") for d in diagnoses]).lower()
    chronic_severe_keywords = ['cirrhosis', 'chronic kidney', 'ckd stage', 'dialysis',
                               'heart failure class iii', 'heart failure class iv',
                               'nyha iii', 'nyha iv', 'immunosuppress', 'hiv', 'aids',
                               'leukemia', 'lymphoma', 'metastat']
    # Helper: check if a keyword match is negated in the source text
    def is_negated(text, keyword):
        """Check if the keyword appears in a negated context in the text.
        
        Handles both immediate negation (e.g., 'no chronic kidney') and
        list-style negation (e.g., 'No known malignancy, chronic liver disease, 
        chronic kidney disease') by splitting into clauses and checking if 
        the keyword's clause contains negation words.
        """
        text_lower = text.lower()
        if keyword not in text_lower:
            return False
        
        # Split text into clauses (by sentence-ending punctuation)
        # Semicolons and periods typically separate independent clauses
        import re as _re
        clauses = _re.split(r'[.;]', text_lower)
        
        negation_words = [
            r'no\s+known', r'no\s+history', r'without', r'denies',
            r'negative\s+for', r'absence\s+of', r'not\s+known',
            r'no\s+alcohol', r'no\s+(?:known\s+)?malignan',
            r'no\s+(?:known\s+)?chronic',
            r'\bno\b',
        ]
        
        for clause in clauses:
            if keyword in clause:
                # Check if this clause also contains a negation word
                for neg_pat in negation_words:
                    if _re.search(neg_pat, clause):
                        return True
        return False

    for kw in chronic_severe_keywords:
        in_pmh = kw in pmh
        in_diag = kw in diag_text
        # Check negation in PMH only (diagnoses are positive assertions)
        if in_pmh and is_negated(pmh, kw):
            continue  # Skip negated mentions
        if in_pmh or in_diag:
            chronic_health_pts = 2  # non-operative or post-operative
            source = "PMH" if in_pmh else "diagnoses"
            notes.append(f"Chronic health: '{kw}' found in {source} → 2 pts")
            break
    if chronic_health_pts == 0:
        notes.append("Chronic health: no severe organ insufficiency → 0 pts")

    total = aps + age_pts + chronic_health_pts
    notes.append(f"APS={aps}, Age={age_pts}, Chronic Health={chronic_health_pts} → Total APACHE II ≈ {total}")

    return total, notes


def estimate_sofa(data: dict) -> tuple:
    """Estimate SOFA score from available vitals and labs.

    SOFA evaluates 6 organ systems (0-4 each, total 0-24).
    Returns (estimated_score, notes_list).
    """
    notes = []
    sofa = 0
    labs = data.get("labs", {})

    # 1. Respiration (PaO2/FiO2)
    # Compute PaO2/FiO2 ratio for proper SOFA scoring
    pao2 = labs.get("pao2") or labs.get("partial pressure of oxygen")
    # Fuzzy match for PaO2 keys (e.g., 'pao2 (arterial)')
    if pao2 is None:
        for key in labs:
            if 'pao2' in key.lower() or 'po2' in key.lower():
                pao2 = labs[key]
                break
    spo2 = labs.get("spo2") or labs.get("oxygen saturation")
    # Fuzzy match for SpO2 keys
    if spo2 is None:
        for key in labs:
            if 'spo2' in key.lower() or 'oxygen saturation' in key.lower():
                spo2 = labs[key]
                break
    fio2 = labs.get("fio2") or labs.get("fi_o2") or labs.get("inspired oxygen")
    # Also search for FiO2 keys containing 'fio2' (e.g., 'fio2 (at sampling)')
    if fio2 is None:
        for key in labs:
            if 'fio2' in key.lower() or 'fi_o2' in key.lower():
                fio2 = labs[key]
                break

    # Check clinical text for FiO2 clues
    all_text_fields = [
        data.get("accessory_examination", ""),
        data.get("present_illness", ""),
        data.get("document_content", ""),
    ]
    combined_text = " ".join([t for t in all_text_fields if t]).lower()

    # Check for mechanical ventilation, but handle negation (e.g., 'Not on mechanical ventilation')
    on_ventilator = False
    vent_keywords = ['ventilator', 'intubat', 'mechanical ventilation', 'mv']
    for kw in vent_keywords:
        if kw in combined_text:
            # Check for negation within a window around the keyword
            idx = combined_text.find(kw)
            window_start = max(0, idx - 30)
            window = combined_text[window_start:idx + len(kw) + 5]
            negation_words = ['not on', 'not intubat', 'no ', 'without', 'not currently']
            is_negated = any(neg in window for neg in negation_words)
            if not is_negated:
                on_ventilator = True
                break

    # Determine FiO2
    fio2_value = None
    if fio2 is not None:
        try:
            fio2_value = float(fio2)
            # If FiO2 is given as percentage (e.g., 21, 40), convert to fraction
            if fio2_value > 1:
                fio2_value = fio2_value / 100.0
        except (ValueError, TypeError):
            pass

    if fio2_value is None:
        if on_ventilator:
            # Assume default ventilator FiO2
            fio2_value = 0.4
        elif 'room air' in combined_text:
            fio2_value = 0.21
        elif 'nasal cannula' in combined_text or 'nc ' in combined_text:
            fio2_value = 0.25  # approximate for low-flow NC
        elif 'non-rebreather' in combined_text or 'nrb' in combined_text:
            fio2_value = 0.9
        elif any(kw in combined_text for kw in ['o2', 'supplemental oxygen', 'face mask']):
            fio2_value = 0.35  # moderate supplemental O2
        else:
            fio2_value = 0.21  # default to room air

    if pao2 is not None:
        try:
            pv = float(pao2)
            pf_ratio = pv / fio2_value
            if pf_ratio < 100:
                sofa += 4; notes.append(f"PaO2 {pv}, FiO2 {fio2_value:.0%}, P/F={pf_ratio:.0f} → Resp 4 pts")
            elif pf_ratio < 200:
                sofa += 3; notes.append(f"PaO2 {pv}, FiO2 {fio2_value:.0%}, P/F={pf_ratio:.0f} → Resp 3 pts")
            elif pf_ratio < 300:
                sofa += 2; notes.append(f"PaO2 {pv}, FiO2 {fio2_value:.0%}, P/F={pf_ratio:.0f} → Resp 2 pts")
            elif pf_ratio < 400:
                sofa += 1; notes.append(f"PaO2 {pv}, FiO2 {fio2_value:.0%}, P/F={pf_ratio:.0f} → Resp 1 pt")
            else:
                sofa += 0; notes.append(f"PaO2 {pv}, FiO2 {fio2_value:.0%}, P/F={pf_ratio:.0f} → Resp 0 pts")
        except (ValueError, TypeError):
            notes.append("Respiration: PaO2 available but not parseable → 0 pts (assume)")
    else:
        # No PaO2 data; if patient is mechanically ventilated for hypoxemic
        # respiratory failure, estimate significant respiratory dysfunction
        if on_ventilator and ('hypoxemic' in combined_text or 'hypoxia' in combined_text or 'respiratory failure' in combined_text):
            # Acute hypoxemic respiratory failure on ventilator → P/F likely < 200
            sofa += 3; notes.append("Respiration: No PaO2/FiO2 but mechanically ventilated for hypoxemic respiratory failure → Resp 3 pts (estimated)")
        elif on_ventilator:
            # Mechanically ventilated → at least some respiratory impairment
            sofa += 2; notes.append("Respiration: No PaO2/FiO2 but mechanically ventilated → Resp 2 pts (estimated)")
        else:
            notes.append("Respiration: PaO2/FiO2 not available → assume 0 pts")

    # 2. Coagulation (Platelets)
    plt = labs.get("platelet") or labs.get("platelets") or labs.get("platelet count") or labs.get("plt")
    if plt is not None:
        try:
            pv = float(plt)
            if pv < 20:
                sofa += 4; notes.append(f"Platelets {pv} → Coag 4 pts")
            elif pv < 50:
                sofa += 3; notes.append(f"Platelets {pv} → Coag 3 pts")
            elif pv < 100:
                sofa += 2; notes.append(f"Platelets {pv} → Coag 2 pts")
            elif pv < 150:
                sofa += 1; notes.append(f"Platelets {pv} → Coag 1 pt")
            else:
                sofa += 0; notes.append(f"Platelets {pv} → Coag 0 pts")
        except (ValueError, TypeError):
            notes.append("Coagulation: Platelet data not parseable → 0 pts (assume)")
    else:
        notes.append("Coagulation: Platelets not available → assume 0 pts")

    # 3. Liver (Bilirubin)
    bili = None
    for key in ["bilirubin", "total bilirubin", "tbil", "bilirubin, total", "tbil"]:
        if key in labs:
            bili = labs[key]
            break
    if bili is None:
        # Fallback: search for any key containing 'bilirubin'
        for key in labs:
            if 'bilirubin' in key:
                bili = labs[key]
                break
    if bili is not None:
        try:
            pv = float(bili)
            if pv >= 12:
                sofa += 4; notes.append(f"Bilirubin {pv} → Liver 4 pts")
            elif pv >= 6:
                sofa += 3; notes.append(f"Bilirubin {pv} → Liver 3 pts")
            elif pv >= 2:
                sofa += 2; notes.append(f"Bilirubin {pv} → Liver 2 pts")
            elif pv >= 1.2:
                sofa += 1; notes.append(f"Bilirubin {pv} → Liver 1 pt")
            else:
                sofa += 0; notes.append(f"Bilirubin {pv} → Liver 0 pts")
        except (ValueError, TypeError):
            notes.append("Liver: Bilirubin not parseable → 0 pts (assume)")
    else:
        notes.append("Liver: Bilirubin not available → assume 0 pts")

    # 4. Cardiovascular (vasopressors / MAP)
    # Check orders for vasopressors; check MAP
    pmh_text = (data.get("past_medical_history") or "").lower()
    doc_text = (data.get("document_content") or "").lower()
    pi_text = (data.get("present_illness") or "").lower()
    ae_text = (data.get("accessory_examination") or "").lower()
    adm_diag_text = (data.get("admission_diagnosis") or "").lower()
    diag_text = " ".join([d.get("diagnosis_name", "") for d in data.get("diagnoses", [])]).lower()
    all_text = pmh_text + " " + doc_text + " " + pi_text + " " + ae_text + " " + adm_diag_text + " " + diag_text

    # Check vasopressor orders from order_inpatient table
    vasopressor_orders = data.get("vasopressor_orders", [])
    has_norepinephrine_order = False
    has_vasopressor_order = False
    has_dopamine_order = False
    has_dobutamine_order = False
    has_epinephrine_order = False
    for order in vasopressor_orders:
        order_name = (order.get("order_name") or "").lower()
        if any(kw in order_name for kw in ['norepinephrine', 'levophed', 'phenylephrine', 'vasopressin', 'angiotensin']):
            has_norepinephrine_order = True
            has_vasopressor_order = True
        if 'dopamine' in order_name:
            has_dopamine_order = True
            has_vasopressor_order = True
        if 'epinephrine' in order_name:
            has_epinephrine_order = True
            has_vasopressor_order = True
        if 'dobutamine' in order_name:
            has_dobutamine_order = True

    # Helper: check if a vasopressor keyword appears in a non-negated context
    def has_non_negated_vasopressor(text, keywords):
        """Check if any vasopressor keyword appears without negation."""
        text_lower = text.lower()
        for kw in keywords:
            if kw not in text_lower:
                continue
            # Find all occurrences and check for negation in a window around each
            idx = 0
            while True:
                idx = text_lower.find(kw, idx)
                if idx == -1:
                    break
                # Check a window of ~40 chars before the keyword for negation
                window_start = max(0, idx - 40)
                window = text_lower[window_start:idx + len(kw) + 5]
                negation_words = ['no ', 'not ', 'without', 'denies', 'negative for', 'absence of', 'no known']
                is_negated = any(neg in window for neg in negation_words)
                if not is_negated:
                    return True
                idx += len(kw)
        return False

    if has_norepinephrine_order or has_non_negated_vasopressor(all_text, ['norepinephrine', 'vasopressor', 'levophed', 'dobutamine >5']):
        sofa += 4; notes.append("Cardiovascular: vasopressor documented (norepinephrine/levophed) → CV 4 pts")
    elif has_dopamine_order or has_epinephrine_order or has_non_negated_vasopressor(all_text, ['dopamine', 'epinephrine']):
        sofa += 3; notes.append("Cardiovascular: inotrope/dopamine documented → CV 3 pts")
    elif has_dobutamine_order or has_non_negated_vasopressor(all_text, ['dobutamine']):
        sofa += 3; notes.append("Cardiovascular: dobutamine documented → CV 3 pts")
    elif any(kw in all_text for kw in ['hypotension', 'map < 70']):
        sofa += 1; notes.append("Cardiovascular: hypotension noted → CV 1 pt")
    else:
        # Check MAP (from clinical text or calculated from SBP/DBP)
        map_val = None
        # First try MAP directly from clinical text
        if data.get("map") is not None:
            try:
                map_val = float(data["map"])
            except (ValueError, TypeError):
                pass
        # Fallback: calculate from SBP/DBP
        if map_val is None:
            sbp = data.get("systolic_bp")
            dbp = data.get("diastolic_bp")
            if sbp and dbp:
                try:
                    map_val = (float(sbp) + 2 * float(dbp)) / 3
                except (ValueError, TypeError):
                    pass
        if map_val is not None:
            if map_val < 70:
                sofa += 1; notes.append(f"Cardiovascular: MAP {map_val:.0f} < 70 → CV 1 pt")
            else:
                sofa += 0; notes.append(f"Cardiovascular: MAP {map_val:.0f} ≥ 70 → CV 0 pts")
        else:
            sofa += 0; notes.append("Cardiovascular: no vasopressors/hypotension → assume 0 pts")

    # 5. CNS (GCS)
    # Estimate GCS from clinical text
    pmh_text = (data.get("past_medical_history") or "").lower()
    doc_text = (data.get("document_content") or "").lower()
    pi_text = (data.get("present_illness") or "").lower()
    ae_text = (data.get("accessory_examination") or "").lower()
    adm_diag = (data.get("admission_diagnosis") or "").lower()
    diag_text_cns = " ".join([d.get("diagnosis_name", "") for d in data.get("diagnoses", [])]).lower()
    all_clinical_text = pmh_text + " " + doc_text + " " + pi_text + " " + ae_text + " " + adm_diag + " " + diag_text_cns

    gcs_sofa = None
    if re.search(r'\bgcs\s*[:=]?\s*(\d+)\b', all_clinical_text):
        gcs_match = re.search(r'\bgcs\s*[:=]?\s*(\d+)\b', all_clinical_text)
        gcs_sofa = int(gcs_match.group(1))
    elif any(kw in all_clinical_text for kw in ['comatose', 'unresponsive', 'deeply comatose']):
        gcs_sofa = 6
    elif any(kw in all_clinical_text for kw in ['somnolent', 'obtunded', 'stupor', 'lethargic']) and 'arousable' in all_clinical_text:
        gcs_sofa = 13
    elif any(kw in all_clinical_text for kw in ['somnolent', 'obtunded', 'stupor', 'lethargic']):
        gcs_sofa = 11
    elif 'confusion' in all_clinical_text or 'encephalopathy' in all_clinical_text:
        gcs_sofa = 13
    elif 'altered mental status' in all_clinical_text:
        gcs_sofa = 13
    elif any(kw in all_clinical_text for kw in ['alert and oriented', 'alert & oriented', 'awake and alert', 'neurologically intact']):
        gcs_sofa = 15
    elif 'intubat' in all_clinical_text and ('sedat' in all_clinical_text or 'ventilat' in all_clinical_text or 'mechanical ventilation' in all_clinical_text):
        # Check if intubation is for respiratory failure without neurological compromise
        respiratory_reason = any(kw in all_clinical_text for kw in ['respiratory failure', 'hypoxem', 'hypoxia', 'respiratory distress', 'ard'])
        neuro_compromise = any(kw in all_clinical_text for kw in ['comatose', 'unresponsive', 'altered mental', 'encephalopathy', 'somnolent', 'obtunded', 'stupor', 'lethargic', 'confusion', 'decreased consciousness'])
        if respiratory_reason and not neuro_compromise:
            gcs_sofa = 15
        else:
            gcs_sofa = 6
    elif 'intubat' in all_clinical_text:
        respiratory_reason = any(kw in all_clinical_text for kw in ['respiratory failure', 'hypoxem', 'hypoxia', 'respiratory distress', 'ard'])
        neuro_compromise = any(kw in all_clinical_text for kw in ['comatose', 'unresponsive', 'altered mental', 'encephalopathy', 'somnolent', 'obtunded', 'stupor', 'lethargic', 'confusion', 'decreased consciousness'])
        if respiratory_reason and not neuro_compromise:
            gcs_sofa = 15
        else:
            gcs_sofa = 8

    if gcs_sofa is not None:
        if gcs_sofa < 6:
            sofa += 4; notes.append(f"CNS: GCS ~{gcs_sofa} → CNS 4 pts")
        elif gcs_sofa <= 9:
            sofa += 3; notes.append(f"CNS: GCS ~{gcs_sofa} → CNS 3 pts")
        elif gcs_sofa <= 12:
            sofa += 2; notes.append(f"CNS: GCS ~{gcs_sofa} → CNS 2 pts")
        elif gcs_sofa <= 14:
            sofa += 1; notes.append(f"CNS: GCS ~{gcs_sofa} (encephalopathy/somnolence) → CNS 1 pt")
        else:
            notes.append(f"CNS: GCS ~{gcs_sofa} → CNS 0 pts")
    else:
        notes.append("CNS: GCS not available → assume 0 pts")

    # 6. Renal (Creatinine / urine output)
    cr = labs.get("creatinine") or labs.get("cr")
    if cr is not None:
        try:
            crv = float(cr)
            if crv >= 5:
                sofa += 4; notes.append(f"Creatinine {crv} → Renal 4 pts")
            elif crv >= 3.5:
                sofa += 3; notes.append(f"Creatinine {crv} → Renal 3 pts")
            elif crv >= 2:
                sofa += 2; notes.append(f"Creatinine {crv} → Renal 2 pts")
            elif crv >= 1.2:
                sofa += 1; notes.append(f"Creatinine {crv} → Renal 1 pt")
            else:
                sofa += 0; notes.append(f"Creatinine {crv} → Renal 0 pts")
        except (ValueError, TypeError):
            notes.append("Renal: Creatinine not parseable → assume 0 pts")
    else:
        # BUN elevated may suggest renal dysfunction
        bun = labs.get("bun") or labs.get("blood urea nitrogen")
        if bun is not None:
            try:
                bunv = float(bun)
                if bunv > 40:
                    sofa += 1; notes.append(f"Renal: Cr not available but BUN {bunv} > 40 → Renal 1 pt (estimate)")
                else:
                    notes.append(f"Renal: Cr not available, BUN {bunv} → assume 0 pts")
            except (ValueError, TypeError):
                notes.append("Renal: Cr and BUN not available → assume 0 pts")
        else:
            notes.append("Renal: Cr not available → assume 0 pts")

    notes.append(f"Estimated SOFA total = {sofa}")
    return sofa, notes


def extract_comorbidity_count(past_medical_history: str, diagnoses: list) -> int:
    """Count chronic comorbidities from past medical history and diagnoses."""
    chronic_keywords = [
        'hypertension', 'diabetes', 'copd', 'chronic obstructive',
        'ckd', 'chronic kidney', 'coronary', 'cad', 'heart failure',
        'cirrhosis', 'chronic liver', 'obesity', 'hiv', 'aids',
        'cancer', 'malignancy', 'carcinoma', 'tumor',
        'rheumatoid', 'lupus', 'sle', 'autoimmune',
        'hypothyroid', 'hyperthyroid', 'thyroid',
        'asthma', 'epilepsy', 'seizure', 'stroke',
        'atrial fibrillation', 'a-fib', 'afib',
        'peripheral vascular', 'pvd',
        'dementia', 'alzheimer',
        'chronic pancreatitis', 'inflammatory bowel',
    ]

    # Check past_medical_history for explicit comorbidity count
    if past_medical_history:
        count_match = re.search(r'(\d+)\s+(?:total\s+)?(?:chronic\s+)?comorbid', past_medical_history, re.IGNORECASE)
        if count_match:
            return int(count_match.group(1))
        # Also check for pattern like "(three total per chart)" or "three total"
        count_match = re.search(r'\(?(three|four|five|six|seven|eight|nine|ten)\s+(?:total\s+)?(?:chronic\s+)?comorbid', past_medical_history, re.IGNORECASE)
        if not count_match:
            count_match = re.search(r'\(?(three|four|five|six|seven|eight|nine|ten)\s+total', past_medical_history, re.IGNORECASE)
        if count_match:
            word_to_num = {'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10}
            word = count_match.group(1).lower()
            if word in word_to_num:
                return word_to_num[word]
        if re.search(r'two\s+(?:total\s+)?(?:chronic\s+)?comorbid', past_medical_history, re.IGNORECASE):
            return 2
        # Check for "multiple chronic comorbidities" with explicit count
        count_match = re.search(r'comorbidit(?:y|ies).*?(\d+)', past_medical_history, re.IGNORECASE)
        if count_match:
            return int(count_match.group(1))
        count_match = re.search(r'(\d+).*?comorbidit', past_medical_history, re.IGNORECASE)
        if count_match:
            return int(count_match.group(1))

    # Count chronic conditions from diagnoses
    chronic_count = 0
    for diag in (diagnoses or []):
        diag_name = (diag.get("diagnosis_name") or "").lower()
        for keyword in chronic_keywords:
            if keyword in diag_name:
                chronic_count += 1
                break

    # Also check PMH text for keywords not found in diagnoses
    # Must handle negation (e.g., 'No known malignancy, chronic liver disease')
    all_text = (past_medical_history or "").lower()
    # Split PMH into clauses (by periods and semicolons) for negation checking
    import re as _re
    pmh_clauses = _re.split(r'[.;]', all_text)
    negation_patterns = [
        r'no\s+known', r'no\s+history', r'without', r'denies',
        r'negative\s+for', r'absence\s+of', r'not\s+known', r'\bno\b',
    ]
    for keyword in chronic_keywords:
        if keyword in all_text:
            found_in_diag = any(
                keyword in (diag.get("diagnosis_name") or "").lower()
                for diag in (diagnoses or [])
            )
            if found_in_diag:
                continue  # Already counted from diagnoses
            # Check if the keyword is negated in PMH
            is_negated = False
            for clause in pmh_clauses:
                if keyword in clause:
                    for neg_pat in negation_patterns:
                        if _re.search(neg_pat, clause):
                            is_negated = True
                            break
                if is_negated:
                    break
            if not is_negated:
                chronic_count += 1

    return chronic_count


def extract_days_before_icu(data: dict) -> int:
    """Determine days in hospital prior to ICU admission."""
    # Method 1: From vital_signs.days_in_hospital
    days_in_hospital = data.get("days_in_hospital")
    if days_in_hospital is not None:
        try:
            days = int(days_in_hospital)
            # If days >= 1, patient was in hospital before ICU measurement
            # NUTRIC only needs 0 vs >=1, so return as-is for binary scoring
            return days
        except (ValueError, TypeError):
            pass

    # Method 2: From admission narrative
    present_illness = data.get("present_illness", "")
    match = re.search(r'(\d+)\s+days?\s+prior', present_illness, re.IGNORECASE)
    if match:
        return int(match.group(1))
    match = re.search(r'admitted\s+(\d+)\s+days?\s+prior', present_illness, re.IGNORECASE)
    if match:
        return int(match.group(1))

    # Method 3: If admitted to ward (not ICU), assume >=1 day
    admission_ward = data.get("admission_ward", "")
    if admission_ward and "icu" not in admission_ward.lower():
        return 1

    return 0


def calculate_nutric_score(
    age: int,
    apache_ii: int,
    sofa: int,
    comorbidities: int,
    days_in_hospital_before_icu: int,
    il6: float = None,
) -> dict:
    """Calculate the NUTRIC Score."""
    breakdown = {}

    # 1. Age scoring
    if age < 50:
        age_points = 0
    elif 50 <= age <= 74:
        age_points = 1
    else:
        age_points = 2
    breakdown["age"] = {"value": age, "points": age_points}

    # 2. APACHE II scoring
    if apache_ii < 15:
        apache_points = 0
    elif 15 <= apache_ii <= 19:
        apache_points = 1
    elif 20 <= apache_ii <= 27:
        apache_points = 2
    else:
        apache_points = 3
    breakdown["apache_ii"] = {"value": apache_ii, "points": apache_points}

    # 3. SOFA scoring
    if sofa < 6:
        sofa_points = 0
    elif 6 <= sofa <= 9:
        sofa_points = 1
    else:
        sofa_points = 2
    breakdown["sofa"] = {"value": sofa, "points": sofa_points}

    # 4. Comorbidities scoring
    if comorbidities <= 1:
        comorbidity_points = 0
    else:
        comorbidity_points = 1
    breakdown["comorbidities"] = {"value": comorbidities, "points": comorbidity_points}

    # 5. Days in hospital before ICU scoring
    if days_in_hospital_before_icu == 0:
        days_points = 0
    else:
        days_points = 1
    breakdown["days_in_hospital_before_icu"] = {"value": days_in_hospital_before_icu, "points": days_points}

    # 6. IL-6 scoring (optional)
    il6_points = None
    if il6 is not None:
        if il6 < 400:
            il6_points = 0
        else:
            il6_points = 1
        breakdown["il6"] = {"value": il6, "points": il6_points, "unit": "pg/mL"}
    else:
        breakdown["il6"] = {"value": None, "points": None, "note": "IL-6 not available"}

    # Calculate total score
    total = age_points + apache_points + sofa_points + comorbidity_points + days_points
    max_score = 8

    if il6_points is not None:
        total += il6_points
        max_score = 9

    # Determine risk category
    if total <= 4:
        risk_category = "Low risk"
        interpretation = "Low nutrition risk (~1% 28-day mortality). Consider standard nutrition approach."
    else:
        risk_category = "High risk"
        interpretation = "High nutrition risk. Consider aggressive nutrition therapy (enteral or parenteral)."

    return {
        "score_breakdown": breakdown,
        "total_score": total,
        "max_score": max_score,
        "risk_category": risk_category,
        "interpretation": interpretation,
        "il6_included": il6_points is not None,
    }


async def main(patient_id: str):
    """Main function to calculate NUTRIC score for a patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await get_patient_data(patient_id, manager)

        # Parse clinical text for vitals/labs when structured tables are empty
        extracted = parse_clinical_text_for_data(data)
        if extracted["vitals"] or extracted["labs"]:
            print("INFO: Parsing clinical text for vitals/lab values (structured data may be incomplete)...")
            for vk, vv in extracted["vitals"].items():
                print(f"  Extracted from text: {vk} = {vv}")
            for lk, lv in extracted["labs"].items():
                print(f"  Extracted from text: {lk} = {lv}")
            data = merge_extracted_data(data, extracted)

        # Extract age
        age = data.get("age")
        if age is None:
            print("ERROR: Could not determine patient age.")
            return
        age = int(age)

        # Extract severity scores
        scores = extract_severity_scores(data)
        apache_ii = scores["apache_ii"]
        sofa = scores["sofa"]

        if apache_ii is None:
            print("WARNING: APACHE II not explicitly documented. Estimating from available vitals/labs...")
            apache_ii, apache_notes = estimate_apache_ii(data)
            for n in apache_notes:
                print(f"  [APACHE II Estimation] {n}")
            print(f"  => Estimated APACHE II = {apache_ii}")
        if sofa is None:
            print("WARNING: SOFA not explicitly documented. Estimating from available vitals/labs...")
            sofa, sofa_notes = estimate_sofa(data)
            for n in sofa_notes:
                print(f"  [SOFA Estimation] {n}")
            print(f"  => Estimated SOFA = {sofa}")

        # Extract comorbidities
        comorbidities = extract_comorbidity_count(
            data.get("past_medical_history", ""),
            data.get("diagnoses", [])
        )

        # Days in hospital before ICU
        days_before_icu = extract_days_before_icu(data)
        # NUTRIC scoring: 0 days = 0 points, >=1 day = 1 point
        days_before_icu_binary = 1 if days_before_icu >= 1 else 0

        # IL-6
        il6 = None
        if data.get("il6_value"):
            try:
                il6 = float(data["il6_value"])
            except (ValueError, TypeError):
                il6 = None

        # Calculate NUTRIC score
        result = calculate_nutric_score(
            age=age,
            apache_ii=apache_ii,
            sofa=sofa,
            comorbidities=comorbidities,
            days_in_hospital_before_icu=days_before_icu_binary,
            il6=il6,
        )

        # Print results
        print("=" * 60)
        print("NUTRIC Score - Nutrition Risk in the Critically Ill")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")
        print(f"\n--- Score Breakdown ---")
        for component, details in result["score_breakdown"].items():
            if "note" in details:
                print(f"  {component:>30s}: {details['value']} ({details['note']})")
            else:
                val_str = str(details['value'])
                if 'unit' in details:
                    val_str += f" {details['unit']}"
                print(f"  {component:>30s}: {val_str} -> {details['points']} point(s)")
        print(f"\n--- Results ---")
        print(f"  Total NUTRIC Score: {result['total_score']} / {result['max_score']}")
        if result['il6_included']:
            print(f"  (Modified NUTRIC with IL-6)")
        else:
            print(f"  (NUTRIC without IL-6)")
        print(f"  Risk Category: {result['risk_category']}")
        print(f"  Interpretation: {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate NUTRIC Score for critically ill patients"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
