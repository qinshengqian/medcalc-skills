#!/usr/bin/env python3
"""
SIRS, Sepsis, and Septic Shock Criteria Calculator (Adult)

Based on:
- 1992 ACCP/SCCM Consensus Conference (Sepsis-1/2) for SIRS, Sepsis, Severe Sepsis
- 2016 Sepsis-3 Definitions (Singer et al., JAMA 2016) for Sepsis-3 and Septic Shock

Classifies adult patients into SIRS, Sepsis, Severe Sepsis, or Septic Shock.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


# Adult SIRS thresholds (Sepsis-1/2)
ADULT_SIRS_THRESHOLDS = {
    "temp_high": 38.0,       # °C
    "temp_low": 36.0,        # °C
    "hr_tachy": 90,          # bpm
    "rr_tachy": 20,          # breaths/min
    "paco2_low": 32,         # mmHg
    "wbc_high": 12.0,        # x10^3/uL
    "wbc_low": 4.0,          # x10^3/uL
    "bands_pct": 10,         # %
}

# Septic Shock thresholds (Sepsis-3)
SEPTIC_SHOCK_THRESHOLDS = {
    "map_target": 65,        # mmHg
    "lactate_threshold": 2,  # mmol/L
}

# Severe Sepsis organ dysfunction thresholds (Sepsis-1/2)
SEVERE_SEPSIS_THRESHOLDS = {
    "sbp_low": 90,           # mmHg
    "map_low": 70,           # mmHg
    "lactate_high": 4,       # mmol/L (severe sepsis cardiovascular dysfunction)
    "pao2_fio2_low": 300,    # mmHg (respiratory dysfunction with resp support)
    "creatinine_high": 2.0,  # mg/dL (renal dysfunction)
    "platelet_low": 100,     # x10^3/uL (hematologic dysfunction)
    "inr_high": 1.5,        # (coagulopathy)
    "bilirubin_high": 2.0,   # mg/dL (hepatic dysfunction)
    "gcs_low": 15,          # (neurologic dysfunction - any acute change)
}


def extract_numeric(value, default=None):
    """Extract the leading numeric value from a string that may contain units.
    Examples: '39.2 C' -> 39.2, '128 /min' -> 128, '82 mmHg' -> 82, '' -> None
    """
    if value is None or (isinstance(value, str) and value.strip() == ''):
        return default
    if isinstance(value, (int, float)):
        try:
            return float(value)
        except (ValueError, TypeError):
            return default
    # Try direct float conversion first (no units)
    try:
        return float(value)
    except (ValueError, TypeError):
        pass
    # Extract leading numeric portion (integer or decimal)
    match = re.match(r'^\s*([-+]?(?:\d+\.?\d*|\.\d+))', str(value))
    if match:
        try:
            return float(match.group(1))
        except (ValueError, TypeError):
            return default
    return default


def safe_float(value, default=None):
    """Safely convert a value to float, handling strings with units."""
    return extract_numeric(value, default)


def safe_int(value, default=None):
    """Safely convert a value to int."""
    if value is None:
        return default
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return default


def parse_mcp_response(response):
    """Parse MCP tool response into a list of row dicts."""
    if isinstance(response, str):
        try:
            parsed = json.loads(response)
            return parse_mcp_response(parsed)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(response, list):
        if len(response) == 1 and isinstance(response[0], dict) and "result" in response[0]:
            return parse_mcp_response(response[0])
        return response

    if isinstance(response, dict):
        if "result" in response:
            inner = response["result"]
            return parse_mcp_response(inner)
        return [response]

    return []


async def query_patient_data(manager, patient_id):
    """Query all relevant patient data from EHR database."""

    # Get patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, patient_name, gender, birth_date
                    FROM patient_information
                    WHERE patient_id = '{patient_id}'"""
        },
    )
    demo_rows = parse_mcp_response(demo_result)
    demographics = demo_rows[0] if demo_rows else {}

    # Get vital signs - get all non-empty rows to find the most abnormal values for SIRS
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT temperature, heart_rate, pulse, breathe,
                    systolic_pressure, diastolic_pressure
                    FROM vital_signs
                    WHERE patient_id = '{patient_id}'
                      AND (
                        (temperature IS NOT NULL AND temperature != '')
                        OR (heart_rate IS NOT NULL AND heart_rate != '')
                        OR (pulse IS NOT NULL AND pulse != '')
                        OR (breathe IS NOT NULL AND breathe != '')
                        OR (systolic_pressure IS NOT NULL AND systolic_pressure != '')
                      )
                    ORDER BY
                        COALESCE(measure_time, '1970-01-01'::timestamp) DESC,
                        after_delivery_days ASC"""
        },
    )
    vs_rows = parse_mcp_response(vs_result)

    # Merge vital sign rows: for each field, take the first non-empty value
    # (most recent row with actual data for that field)
    vital_signs = {}
    for row in vs_rows:
        for key in ['temperature', 'heart_rate', 'pulse', 'breathe', 'systolic_pressure', 'diastolic_pressure']:
            val = row.get(key, '')
            if val and str(val).strip() != '' and key not in vital_signs:
                vital_signs[key] = val

    # Get laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
                    FROM laboratory_result
                    WHERE patient_id = '{patient_id}'
                    ORDER BY report_time DESC"""
        },
    )
    lab_rows = parse_mcp_response(lab_result)

    # Parse lab results into a dictionary keyed by lowercase test_item_name
    LAB_ALIASES = {
        "white blood cell count": ["wbc", "white blood cell", "wbc count"],
        "bands": ["band neutrophils %", "band", "bands %", "immature granulocytes", "band forms"],
        "platelet count": ["platelets", "plt", "platelet"],
        "c-reactive protein": ["crp", "c reactive protein"],
        "procalcitonin": ["pct"],
        "lactate": ["lactic acid", "serum lactate", "l-lactate"],
        "l-lactate": ["lactate", "lactic acid", "serum lactate"],
        "creatinine": ["cr", "serum creatinine"],
        "blood urea nitrogen": ["bun"],
        "alanine aminotransferase": ["alt", "sgpt"],
        "aspartate aminotransferase": ["ast", "sgot"],
        "total bilirubin": ["bili", "bilirubin", "t bili"],
        "inr": ["international normalized ratio"],
        "fibrinogen": ["fibrinogen level"],
        "d-dimer": ["d dimer", "ddimer"],
        "spo2": ["oxygen saturation", "o2 saturation", "pulse oximetry"],
        "hemoglobin": ["hb", "hgb"],
        "hematocrit": ["hct"],
        "paco2": ["pco2", "arterial pco2", "pa co2"],
        "pao2": ["po2", "arterial po2", "pa o2"],
        "fio2": ["fi o2", "fraction of inspired oxygen"],
        "ph": ["arterial ph", "blood ph"],
    }

    # Build reverse alias map: alias_value -> primary_key
    reverse_alias = {}
    for primary_key, aliases in LAB_ALIASES.items():
        for alias in aliases:
            reverse_alias[alias] = primary_key

    labs = {}
    for item in lab_rows:
        test_name = item.get("test_item_name", "").lower().strip()
        result_val = item.get("test_result")
        lab_entry = {
            "value": result_val,
            "unit": item.get("unit"),
            "normal_low": item.get("normal_low"),
            "normal_high": item.get("normal_high"),
            "abnormal_flag": item.get("abnormal_flag"),
        }
        # Only store first occurrence (most recent, since ordered by report_time DESC)
        if test_name not in labs:
            labs[test_name] = lab_entry
        # Add forward aliases (only if not already present)
        if test_name in LAB_ALIASES:
            for alias in LAB_ALIASES[test_name]:
                if alias not in labs:
                    labs[alias] = lab_entry
        # Add reverse aliases: if test_name matches an alias value, also map to the primary key
        if test_name in reverse_alias:
            primary_key = reverse_alias[test_name]
            if primary_key not in labs:
                labs[primary_key] = lab_entry

    # Get admission record for clinical context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT chief_complaints, present_illness, physical_examination,
                    admission_diagnosis, initial_diagnosis
                    FROM admission_record
                    WHERE patient_id = '{patient_id}'
                    LIMIT 1"""
        },
    )
    admit_rows = parse_mcp_response(admit_result)
    admission = admit_rows[0] if admit_rows else {}

    # Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, main_flag, diagnosis_class_name
                    FROM diagnostic_record
                    WHERE patient_id = '{patient_id}'"""
        },
    )
    diag_rows = parse_mcp_response(diag_result)

    # Get vasopressor orders
    vp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT order_name, once_dose, dose_unit, frequency, usage, order_state_name
                    FROM order_inpatient
                    WHERE patient_id = '{patient_id}'
                      AND (LOWER(order_name) LIKE '%norepinephrine%'
                        OR LOWER(order_name) LIKE '%vasopress%'
                        OR LOWER(order_name) LIKE '%dopamine%'
                        OR LOWER(order_name) LIKE '%epinephrine%'
                        OR LOWER(order_name) LIKE '%phenylephrine%'
                        OR LOWER(order_name) LIKE '%vasopressin%')
                    ORDER BY order_begin_time DESC"""
        },
    )
    vp_rows = parse_mcp_response(vp_result)

    # Get crystalloid/fluid resuscitation orders
    fluid_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT order_name, once_dose, dose_unit, frequency, usage, order_state_name
                    FROM order_inpatient
                    WHERE patient_id = '{patient_id}'
                      AND (LOWER(order_name) LIKE '%crystalloid%'
                        OR LOWER(order_name) LIKE '%saline%'
                        OR LOWER(order_name) LIKE '%lactated%'
                        OR LOWER(order_name) LIKE '%ringer%'
                        OR LOWER(order_name) LIKE '%fluid%'
                        OR LOWER(order_name) LIKE '%bolus%')
                    ORDER BY order_begin_time DESC"""
        },
    )
    fluid_rows = parse_mcp_response(fluid_result)

    return demographics, vital_signs, labs, admission, diag_rows, vp_rows, fluid_rows


def assess_sirs(vital_signs, labs, thresholds):
    """Assess SIRS criteria based on vital signs and lab results (Sepsis-1/2)."""
    sirs_criteria = {}

    # 1. Temperature
    temp = safe_float(vital_signs.get("temperature"))
    if temp is not None:
        temp_abnormal = temp > thresholds["temp_high"] or temp < thresholds["temp_low"]
    else:
        temp_abnormal = False
    sirs_criteria["temperature"] = {
        "met": temp_abnormal,
        "value": temp,
        "threshold_high": thresholds["temp_high"],
        "threshold_low": thresholds["temp_low"],
    }

    # 2. Heart Rate
    hr = safe_float(vital_signs.get("heart_rate") or vital_signs.get("pulse"))
    if hr is not None:
        hr_abnormal = hr > thresholds["hr_tachy"]
    else:
        hr_abnormal = False
    sirs_criteria["heart_rate"] = {
        "met": hr_abnormal,
        "value": hr,
        "threshold_tachy": thresholds["hr_tachy"],
    }

    # 3. Respiratory Rate or PaCO2
    rr = safe_float(vital_signs.get("breathe"))
    paco2_data = labs.get("paco2", labs.get("pco2", {}))
    paco2_value = safe_float(paco2_data.get("value"))

    rr_abnormal = False
    rr_detail = {}
    if rr is not None:
        rr_abnormal = rr > thresholds["rr_tachy"]
        rr_detail["respiratory_rate"] = {
            "value": rr,
            "threshold": thresholds["rr_tachy"],
            "abnormal": rr_abnormal,
        }
    if paco2_value is not None:
        paco2_abnormal = paco2_value < thresholds["paco2_low"]
        rr_detail["paco2"] = {
            "value": paco2_value,
            "threshold": thresholds["paco2_low"],
            "abnormal": paco2_abnormal,
        }
        # RR criterion met if either RR >20 OR PaCO2 <32
        rr_abnormal = rr_abnormal or paco2_abnormal

    sirs_criteria["respiratory"] = {
        "met": rr_abnormal,
        "details": rr_detail,
    }

    # 4. Leukocyte count or band forms
    wbc_data = labs.get("white blood cell count", labs.get("wbc", {}))
    wbc_value = safe_float(wbc_data.get("value"))
    wbc_abnormal = False
    if wbc_value is not None:
        wbc_abnormal = wbc_value > thresholds["wbc_high"] or wbc_value < thresholds["wbc_low"]

    # Bands
    bands_data = labs.get("bands", labs.get("band neutrophils %", {}))
    bands_value = safe_float(bands_data.get("value"))
    bands_abnormal = False
    if bands_value is not None:
        bands_abnormal = bands_value > thresholds["bands_pct"]

    leukocyte_abnormal = wbc_abnormal or bands_abnormal
    sirs_criteria["leukocyte_bands"] = {
        "met": leukocyte_abnormal,
        "wbc_value": wbc_value,
        "wbc_abnormal": wbc_abnormal,
        "wbc_threshold_high": thresholds["wbc_high"],
        "wbc_threshold_low": thresholds["wbc_low"],
        "bands_value": bands_value,
        "bands_abnormal": bands_abnormal,
        "bands_threshold": thresholds["bands_pct"],
    }

    # SIRS determination: ≥2 of 4 criteria
    criteria_met_count = sum(1 for c in sirs_criteria.values() if c["met"])
    sirs_present = criteria_met_count >= 2

    return sirs_present, sirs_criteria, criteria_met_count


def assess_suspected_infection(labs, admission, diagnoses):
    """Assess whether there is suspected or proven infection."""
    suspected = False
    evidence = []

    present_illness = (admission.get("present_illness", "") or "").lower()
    admission_diagnosis = (admission.get("admission_diagnosis", "") or "").lower()
    initial_diagnosis = (admission.get("initial_diagnosis", "") or "").lower()
    chief_complaints = (admission.get("chief_complaints", "") or "").lower()
    combined_text = f"{present_illness} {admission_diagnosis} {initial_diagnosis} {chief_complaints}"

    # Infection-related keywords
    infection_keywords = [
        "pneumonia", "infection", "sepsis", "septic", "abscess", "cellulitis",
        "meningitis", "encephalitis", "endocarditis", "osteomyelitis", "pyelonephritis",
        "cystitis", "cholangitis", "peritonitis", "appendicitis", "bacteremia",
        "fungemia", "candidemia", "empyema", "pharyngitis", "tonsillitis",
        "bronchitis", "sinusitis", "otitis", "mastoiditis", "dermatitis",
        "wound infection", "surgical site infection", "uti", "urinary tract",
        "febrile neutropenia", "neutropenic fever", "neutropenic sepsis",
        "mucositis", "enterocolitis", "colitis",
    ]

    for keyword in infection_keywords:
        if keyword in combined_text:
            suspected = True
            evidence.append(f"Infection keyword found in clinical notes: '{keyword}'")
            break

    # Check diagnostic records
    for diag in diagnoses:
        diag_name = (diag.get("diagnosis_name", "") or "").lower()
        for keyword in infection_keywords:
            if keyword in diag_name:
                suspected = True
                evidence.append(f"Infection-related diagnosis: '{diag.get('diagnosis_name', '')}' ({diag.get('diagnosis_class_name', '')})")
                break

    # Check for elevated inflammatory markers as supporting evidence
    crp_data = labs.get("c-reactive protein", labs.get("crp", {}))
    crp_value = safe_float(crp_data.get("value"))
    if crp_value is not None and crp_value > 10:
        evidence.append(f"Elevated CRP: {crp_value} mg/L (supporting)")

    procalc_data = labs.get("procalcitonin", labs.get("pct", {}))
    procalc_value = safe_float(procalc_data.get("value"))
    if procalc_value is not None and procalc_value > 2:
        evidence.append(f"Elevated procalcitonin: {procalc_value} ng/mL (supporting)")

    il6_data = labs.get("interleukin-6", labs.get("il-6", labs.get("il6", {})))
    il6_value = safe_float(il6_data.get("value"))
    if il6_value is not None and il6_value > 7:
        evidence.append(f"Elevated IL-6: {il6_value} pg/mL (supporting)")

    return suspected, evidence


def assess_organ_dysfunction(vital_signs, labs, admission, vasopressor_orders, thresholds):
    """Assess organ dysfunction for severe sepsis determination (Sepsis-1/2)."""
    organ_dysfunction = {}

    # Combine clinical text for parsing
    physical_exam = (admission.get("physical_examination", "") or "").lower()
    present_illness = (admission.get("present_illness", "") or "").lower()
    clinical_text = f"{physical_exam} {present_illness}"

    # ========== Cardiovascular Dysfunction ==========
    cv_dysfunction = False
    cv_details = []

    # Check MAP from vital signs
    sys_bp = safe_float(vital_signs.get("systolic_pressure"))
    dia_bp = safe_float(vital_signs.get("diastolic_pressure"))
    map_value = None

    if sys_bp is not None and dia_bp is not None:
        map_value = (sys_bp + 2 * dia_bp) / 3
        if map_value < thresholds["map_low"]:
            cv_dysfunction = True
            cv_details.append(f"Hypotension: MAP {map_value:.0f} < {thresholds['map_low']} mmHg")
    
    # Try to parse MAP from clinical text
    if map_value is None:
        map_match = re.search(r'map\s*(\d+)', clinical_text)
        if map_match:
            map_value = float(map_match.group(1))
            if map_value < thresholds["map_low"]:
                cv_dysfunction = True
                cv_details.append(f"Hypotension: MAP {map_value:.0f} < {thresholds['map_low']} mmHg (from notes)")

    # Check SBP
    if sys_bp is not None and sys_bp < thresholds["sbp_low"]:
        cv_dysfunction = True
        cv_details.append(f"Hypotension: SBP {sys_bp} < {thresholds['sbp_low']} mmHg")

    # Check vasopressor requirement
    on_vasopressors = False
    vp_names = []
    for vp_order in vasopressor_orders:
        order_name = (vp_order.get("order_name", "") or "").lower()
        order_state = (vp_order.get("order_state_name", "") or "").lower()
        if "active" in order_state or "start" in order_state or "running" in order_state:
            on_vasopressors = True
            vp_names.append(vp_order.get("order_name", ""))

    # Also check clinical text for vasopressor mention
    vp_keywords = ["norepinephrine", "vasopressor", "dopamine", "epinephrine", "phenylephrine", "vasopressin", "levophed"]
    vp_from_text = False
    for kw in vp_keywords:
        if kw in clinical_text:
            on_vasopressors = True
            vp_from_text = True
            vp_names.append(kw)
            break

    if on_vasopressors:
        cv_dysfunction = True
        vp_str = ", ".join(set(vp_names))
        cv_details.append(f"Vasopressor requirement: {vp_str}")

    # Check lactate for severe sepsis (>4 mmol/L)
    lactate_data = labs.get("lactate", labs.get("lactic acid", labs.get("serum lactate", {})))
    lactate_value = safe_float(lactate_data.get("value"))
    if lactate_value is not None and lactate_value > thresholds["lactate_high"]:
        cv_dysfunction = True
        cv_details.append(f"Elevated lactate: {lactate_value} > {thresholds['lactate_high']} mmol/L")

    organ_dysfunction["cardiovascular"] = {"present": cv_dysfunction, "details": cv_details}

    # ========== Respiratory Dysfunction ==========
    resp_dysfunction = False
    resp_details = []

    # PaO2/FiO2 ratio
    pao2_data = labs.get("pao2", labs.get("po2", {}))
    fio2_data = labs.get("fio2", labs.get("fi o2", {}))
    pao2_value = safe_float(pao2_data.get("value"))
    fio2_value = safe_float(fio2_data.get("value"))

    pf_ratio = None
    if pao2_value is not None and fio2_value is not None and fio2_value > 0:
        # FiO2 may be fraction (0.21-1.0) or percentage (21-100)
        if fio2_value <= 1.0:
            fio2_pct = fio2_value * 100
        else:
            fio2_pct = fio2_value
        pf_ratio = pao2_value / (fio2_pct / 100)

        on_respiratory_support = "ventilat" in clinical_text or "intubat" in clinical_text or "cpap" in clinical_text or "bipap" in clinical_text or "mechanical" in clinical_text

        if pf_ratio < thresholds["pao2_fio2_low"] and on_respiratory_support:
            resp_dysfunction = True
            resp_details.append(f"PaO2/FiO2 ratio: {pf_ratio:.0f} < {thresholds['pao2_fio2_low']} with respiratory support")
        elif pf_ratio < thresholds["pao2_fio2_low"]:
            resp_dysfunction = True
            resp_details.append(f"PaO2/FiO2 ratio: {pf_ratio:.0f} < {thresholds['pao2_fio2_low']}")

    if "ards" in clinical_text:
        resp_dysfunction = True
        resp_details.append("ARDS noted in clinical documentation")

    organ_dysfunction["respiratory"] = {"present": resp_dysfunction, "details": resp_details}

    # ========== Renal Dysfunction ==========
    renal_dysfunction = False
    renal_details = []

    cr_data = labs.get("creatinine", labs.get("serum creatinine", {}))
    cr_value = safe_float(cr_data.get("value"))
    if cr_value is not None and cr_value > thresholds["creatinine_high"]:
        renal_dysfunction = True
        renal_details.append(f"Elevated creatinine: {cr_value} > {thresholds['creatinine_high']} mg/dL")

    # Check for low urine output in clinical text
    if "oliguria" in clinical_text or "low urine output" in clinical_text or "anuria" in clinical_text:
        renal_dysfunction = True
        renal_details.append("Low urine output noted")

    organ_dysfunction["renal"] = {"present": renal_dysfunction, "details": renal_details}

    # ========== Hematologic Dysfunction ==========
    heme_dysfunction = False
    heme_details = []

    plt_data = labs.get("platelet count", labs.get("platelets", labs.get("plt", {})))
    plt_value = safe_float(plt_data.get("value"))
    if plt_value is not None and plt_value < thresholds["platelet_low"]:
        heme_dysfunction = True
        heme_details.append(f"Thrombocytopenia: Platelets {plt_value} < {thresholds['platelet_low']} x10^3/uL")

    inr_data = labs.get("inr", labs.get("international normalized ratio", {}))
    inr_value = safe_float(inr_data.get("value"))
    if inr_value is not None and inr_value > thresholds["inr_high"]:
        heme_dysfunction = True
        heme_details.append(f"Coagulopathy: INR {inr_value} > {thresholds['inr_high']}")

    organ_dysfunction["hematologic"] = {"present": heme_dysfunction, "details": heme_details}

    # ========== Hepatic Dysfunction ==========
    hepatic_dysfunction = False
    hepatic_details = []

    bili_data = labs.get("total bilirubin", labs.get("bilirubin", labs.get("bili", {})))
    bili_value = safe_float(bili_data.get("value"))
    if bili_value is not None and bili_value > thresholds["bilirubin_high"]:
        hepatic_dysfunction = True
        hepatic_details.append(f"Elevated bilirubin: {bili_value} > {thresholds['bilirubin_high']} mg/dL")

    organ_dysfunction["hepatic"] = {"present": hepatic_dysfunction, "details": hepatic_details}

    # ========== Neurologic Dysfunction ==========
    neuro_dysfunction = False
    neuro_details = []

    # Check GCS from clinical text
    gcs_match = re.search(r'gcs\s*~?(\d+)', clinical_text)
    if gcs_match:
        gcs_value = int(gcs_match.group(1))
        if gcs_value < 15:
            neuro_dysfunction = True
            neuro_details.append(f"Depressed GCS: {gcs_value} < 15")

    # Check for acute mental status change
    msk_keywords = ["altered mental status", "somnolent", "obtunded", "comatose", "confused", "delirium", "lethargic", "encephalopathy"]
    for kw in msk_keywords:
        if kw in clinical_text:
            neuro_dysfunction = True
            neuro_details.append(f"Acute change in mental status: {kw}")
            break

    organ_dysfunction["neurologic"] = {"present": neuro_dysfunction, "details": neuro_details}

    return organ_dysfunction


def assess_septic_shock(labs, admission, vasopressor_orders, fluid_orders, lactate_value, map_value):
    """Assess septic shock criteria (Sepsis-3).
    
    Septic shock = Sepsis + BOTH:
    1. Vasopressor requirement to maintain MAP ≥65 mmHg
    2. Serum lactate >2 mmol/L
    Both despite adequate volume resuscitation.
    """
    shock_criteria = {}

    # Criterion 1: Vasopressor requirement for MAP ≥65
    on_vasopressors = False
    vp_details = []

    # Check vasopressor orders
    for vp_order in vasopressor_orders:
        order_name = (vp_order.get("order_name", "") or "").lower()
        order_state = (vp_order.get("order_state_name", "") or "").lower()
        if "active" in order_state or "start" in order_state or "running" in order_state:
            on_vasopressors = True
            vp_details.append(f"Active vasopressor order: {vp_order.get('order_name', '')} {vp_order.get('once_dose', '')} {vp_order.get('dose_unit', '')}")

    # Check clinical text for vasopressor
    clinical_text = ((admission.get("physical_examination", "") or "") + " " + (admission.get("present_illness", "") or "")).lower()
    vp_keywords = ["norepinephrine", "vasopressor", "dopamine", "epinephrine", "phenylephrine", "vasopressin", "levophed"]
    for kw in vp_keywords:
        if kw in clinical_text and not on_vasopressors:
            on_vasopressors = True
            vp_details.append(f"Vasopressor mentioned in clinical notes: {kw}")
            break

    shock_criteria["vasopressor_required"] = {
        "met": on_vasopressors,
        "details": vp_details,
    }

    # Criterion 2: Lactate >2 mmol/L
    lactate_above_threshold = False
    lactate_details = []
    if lactate_value is not None and lactate_value > SEPTIC_SHOCK_THRESHOLDS["lactate_threshold"]:
        lactate_above_threshold = True
        lactate_details.append(f"Lactate {lactate_value} > {SEPTIC_SHOCK_THRESHOLDS['lactate_threshold']} mmol/L")

    shock_criteria["lactate_elevated"] = {
        "met": lactate_above_threshold,
        "value": lactate_value,
        "threshold": SEPTIC_SHOCK_THRESHOLDS["lactate_threshold"],
        "details": lactate_details,
    }

    # Adequate fluid resuscitation check
    adequate_fluids = False
    fluid_details = []

    for fl_order in fluid_orders:
        order_name = (fl_order.get("order_name", "") or "").lower()
        order_state = (fl_order.get("order_state_name", "") or "").lower()
        if "complet" in order_state or "given" in order_state:
            adequate_fluids = True
            fluid_details.append(f"Fluid resuscitation: {fl_order.get('order_name', '')} - {order_state}")

    if "crystalloid" in clinical_text or "fluid resuscitation" in clinical_text or "30 ml/kg" in clinical_text or "bolus" in clinical_text:
        adequate_fluids = True
        fluid_details.append("Fluid resuscitation mentioned in clinical notes")

    shock_criteria["adequate_fluid_resuscitation"] = {
        "met": adequate_fluids,
        "details": fluid_details,
    }

    # Septic shock = vasopressors for MAP ≥65 AND lactate >2, despite adequate fluids
    septic_shock = on_vasopressors and lactate_above_threshold

    return septic_shock, shock_criteria


def assess_qsofa(vital_signs, labs, admission):
    """Assess qSOFA criteria (Sepsis-3 bedside screening).
    
    qSOFA: ≥2 of:
    1. Altered mentation (GCS <15)
    2. SBP ≤100 mmHg
    3. RR ≥22/min
    """
    qsofa_criteria = {}

    # 1. Altered mentation
    clinical_text = ((admission.get("physical_examination", "") or "") + " " + (admission.get("present_illness", "") or "")).lower()
    altered_mentation = False
    gcs_match = re.search(r'gcs\s*~?(\d+)', clinical_text)
    if gcs_match:
        gcs_value = int(gcs_match.group(1))
        altered_mentation = gcs_value < 15
    else:
        msk_keywords = ["somnolent", "obtunded", "comatose", "confused", "delirium", "lethargic", "altered mental status"]
        altered_mentation = any(kw in clinical_text for kw in msk_keywords)
    qsofa_criteria["altered_mentation"] = altered_mentation

    # 2. SBP ≤100
    sbp = safe_float(vital_signs.get("systolic_pressure"))
    sbp_low = False
    if sbp is not None:
        sbp_low = sbp <= 100
    qsofa_criteria["sbp_le_100"] = sbp_low

    # 3. RR ≥22
    rr = safe_float(vital_signs.get("breathe"))
    rr_high = False
    if rr is not None:
        rr_high = rr >= 22
    qsofa_criteria["rr_ge_22"] = rr_high

    qsofa_score = sum(1 for v in qsofa_criteria.values() if v)
    qsofa_positive = qsofa_score >= 2

    return qsofa_positive, qsofa_score, qsofa_criteria


async def main(patient_id):
    """Main calculation function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 0: Query patient data
        demographics, vital_signs, labs, admission, diagnoses, vasopressor_orders, fluid_orders = \
            await query_patient_data(manager, patient_id)

        # Get lactate for use in multiple assessments
        lactate_data = labs.get("lactate", labs.get("lactic acid", labs.get("serum lactate", {})))
        lactate_value = safe_float(lactate_data.get("value"))

        # Get MAP for use in multiple assessments
        sys_bp = safe_float(vital_signs.get("systolic_pressure"))
        dia_bp = safe_float(vital_signs.get("diastolic_pressure"))
        map_value = None
        if sys_bp is not None and dia_bp is not None:
            map_value = (sys_bp + 2 * dia_bp) / 3
        else:
            clinical_text = ((admission.get("physical_examination", "") or "") + " " + (admission.get("present_illness", "") or "")).lower()
            map_match = re.search(r'map\s*(\d+)', clinical_text)
            if map_match:
                map_value = float(map_match.group(1))

        # ==============================
        # Step 1: SIRS Assessment (Sepsis-1/2)
        # ==============================
        sirs_present, sirs_criteria, criteria_met_count = assess_sirs(
            vital_signs, labs, ADULT_SIRS_THRESHOLDS
        )

        # ==============================
        # Step 2: Suspected Infection
        # ==============================
        suspected_infection, infection_evidence = assess_suspected_infection(
            labs, admission, diagnoses
        )

        # ==============================
        # Step 3: Sepsis (Sepsis-1/2)
        # ==============================
        sepsis_present = sirs_present and suspected_infection

        # ==============================
        # Step 4: qSOFA Screening (Sepsis-3)
        # ==============================
        qsofa_positive, qsofa_score, qsofa_criteria = assess_qsofa(
            vital_signs, labs, admission
        )

        # ==============================
        # Step 5: Organ Dysfunction (Severe Sepsis - Sepsis-1/2)
        # ==============================
        organ_dysfunction = assess_organ_dysfunction(
            vital_signs, labs, admission, vasopressor_orders, SEVERE_SEPSIS_THRESHOLDS
        )
        organ_dysfunction_count = sum(1 for od in organ_dysfunction.values() if od["present"])

        # ==============================
        # Step 6: Severe Sepsis (Sepsis-1/2)
        # ==============================
        severe_sepsis = sepsis_present and organ_dysfunction_count >= 1

        # ==============================
        # Step 7: Septic Shock (Sepsis-3)
        # ==============================
        septic_shock, shock_criteria = assess_septic_shock(
            labs, admission, vasopressor_orders, fluid_orders, lactate_value, map_value
        )
        # Septic shock requires sepsis to be present
        # Under Sepsis-3: sepsis = infection + organ dysfunction (not just SIRS-based)
        sepsis3_present = suspected_infection and organ_dysfunction_count >= 1
        septic_shock = septic_shock and (sepsis_present or sepsis3_present)

        # ==============================
        # Print Results
        # ==============================
        print("=" * 70)
        print("SIRS, SEPSIS, AND SEPTIC SHOCK ASSESSMENT (ADULT)")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        print(f"Patient Name: {demographics.get('patient_name', 'N/A')}")
        print(f"Gender: {demographics.get('gender', 'N/A')}")

        # SIRS Criteria
        print("\n" + "=" * 70)
        print("STEP 1: SIRS CRITERIA (Sepsis-1/2, 1992 ACCP/SCCM)")
        print("=" * 70)
        print(f"Requirement: ≥2 of 4 criteria")
        for criterion, details in sirs_criteria.items():
            status = "✓ MET" if details["met"] else "✗ Not Met"
            print(f"  {criterion}: {status}")
            for k, v in details.items():
                if k != "met" and k != "details":
                    print(f"    {k}: {v}")
                elif k == "details":
                    for sub_k, sub_v in v.items():
                        print(f"    {sub_k}: {sub_v}")
        print(f"\n  Criteria met: {criteria_met_count}/4")
        print(f"  *** SIRS: {'PRESENT' if sirs_present else 'NOT PRESENT'} ***")

        # Suspected Infection
        print("\n" + "=" * 70)
        print("STEP 2: SUSPECTED/PROVEN INFECTION")
        print("=" * 70)
        print(f"  Suspected/proven infection: {'Yes' if suspected_infection else 'No'}")
        if infection_evidence:
            print("  Evidence:")
            for e in infection_evidence:
                print(f"    - {e}")

        # Sepsis
        print("\n" + "=" * 70)
        print("STEP 3: SEPSIS (Sepsis-1/2)")
        print("=" * 70)
        print(f"  SIRS present: {'Yes' if sirs_present else 'No'}")
        print(f"  Suspected/proven infection: {'Yes' if suspected_infection else 'No'}")
        print(f"  *** SEPSIS (Sepsis-1/2): {'PRESENT' if sepsis_present else 'NOT PRESENT'} ***")

        # qSOFA
        print("\n" + "=" * 70)
        print("STEP 4: qSOFA SCREENING (Sepsis-3)")
        print("=" * 70)
        print(f"  Requirement: ≥2 of 3 criteria")
        for criterion, met in qsofa_criteria.items():
            status = "✓ MET" if met else "✗ Not Met"
            print(f"  {criterion}: {status}")
        print(f"  qSOFA score: {qsofa_score}/3")
        print(f"  *** qSOFA: {'POSITIVE (identifies risk of poor outcome)' if qsofa_positive else 'NEGATIVE'} ***")

        # Organ Dysfunction
        print("\n" + "=" * 70)
        print("STEP 5: ORGAN DYSFUNCTION")
        print("=" * 70)
        for organ, details in organ_dysfunction.items():
            status = "DYSFUNCTION" if details["present"] else "Normal"
            print(f"  {organ}: {status}")
            if details["details"]:
                for d in details["details"]:
                    print(f"    - {d}")
        print(f"\n  Total organ dysfunctions: {organ_dysfunction_count}")

        # Severe Sepsis
        print("\n" + "=" * 70)
        print("STEP 6: SEVERE SEPSIS (Sepsis-1/2)")
        print("=" * 70)
        print(f"  Sepsis present: {'Yes' if sepsis_present else 'No'}")
        print(f"  Organ dysfunction present: {'Yes' if organ_dysfunction_count >= 1 else 'No'}")
        print(f"  *** SEVERE SEPSIS: {'YES' if severe_sepsis else 'NO'} ***")

        # Septic Shock
        print("\n" + "=" * 70)
        print("STEP 7: SEPTIC SHOCK (Sepsis-3)")
        print("=" * 70)
        print(f"  Requirement: Sepsis + vasopressors for MAP ≥65 + lactate >2 mmol/L despite fluid resuscitation")
        for criterion, details in shock_criteria.items():
            if isinstance(details, dict):
                status = "✓ MET" if details.get("met") else "✗ Not Met"
                print(f"  {criterion}: {status}")
                if details.get("details"):
                    for d in details["details"]:
                        print(f"    - {d}")
                if "value" in details:
                    print(f"    value: {details['value']}")
                if "threshold" in details:
                    print(f"    threshold: {details['threshold']}")
        print(f"  *** SEPTIC SHOCK: {'YES' if septic_shock else 'NO'} ***")

        # Sepsis-3: sepsis = infection + organ dysfunction
        sepsis3_present = suspected_infection and organ_dysfunction_count >= 1

        # Final Classification
        print("\n" + "=" * 70)
        print("FINAL CLASSIFICATION")
        print("=" * 70)
        if septic_shock:
            classification = "SEPTIC SHOCK"
        elif severe_sepsis or (sepsis3_present and organ_dysfunction_count >= 1):
            classification = "SEVERE SEPSIS / SEPSIS (Sepsis-3)"
        elif sepsis_present or sepsis3_present:
            classification = "SEPSIS"
        elif sirs_present:
            classification = "SIRS (without proven/suspected infection)"
        else:
            classification = "No SIRS/Sepsis criteria met"

        print(f"\n  Classification: {classification}")
        print(f"\n  SIRS-1/2 Framework: {'Septic Shock' if septic_shock else 'Severe Sepsis' if severe_sepsis else 'Sepsis' if sepsis_present else 'SIRS only' if sirs_present else 'None'}")
        print(f"  Sepsis-3 Framework: {'Septic Shock' if septic_shock else 'Sepsis (organ dysfunction)' if sepsis3_present else 'Infection without sepsis' if suspected_infection else 'No sepsis'}")

        if lactate_value is not None:
            print(f"\n  Key Lactate: {lactate_value} mmol/L", end="")
            if lactate_value > 4:
                print(" (significantly elevated, associated with high mortality)")
            elif lactate_value > 2:
                print(" (elevated, meets septic shock lactate criterion)")
            else:
                print(" (within normal range)")

        if map_value is not None:
            print(f"  Key MAP: {map_value:.0f} mmHg", end="")
            if map_value < 65:
                print(" (below target of 65 mmHg)")
            else:
                print(" (at or above target)")

        # Output JSON result
        result = {
            "patient_id": patient_id,
            "sirs_present": sirs_present,
            "sirs_criteria_count": criteria_met_count,
            "sirs_criteria": {k: v["met"] for k, v in sirs_criteria.items()},
            "suspected_infection": suspected_infection,
            "sepsis_present": sepsis_present,
            "qsofa_positive": qsofa_positive,
            "qsofa_score": qsofa_score,
            "organ_dysfunction_count": organ_dysfunction_count,
            "organ_dysfunction": {k: v["present"] for k, v in organ_dysfunction.items()},
            "severe_sepsis": severe_sepsis,
            "septic_shock": septic_shock,
            "lactate_value": lactate_value,
            "map_value": map_value,
            "classification": classification,
        }
        print(f"\n--- JSON RESULT ---")
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SIRS, Sepsis, and Septic Shock Criteria Calculator (Adult)")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))