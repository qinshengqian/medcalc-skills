#!/usr/bin/env python3
"""
Sequential Organ Failure Assessment (SOFA) Score Calculator

Calculates the SOFA score for ICU patients based on 6 organ systems:
1. Respiration (PaO2/FiO2 ratio)
2. Coagulation (Platelet count)
3. Liver (Bilirubin)
4. Cardiovascular (MAP and vasopressors)
5. CNS (Glasgow Coma Scale)
6. Renal (Creatinine and urine output)
"""

import os
import sys
import json
import asyncio
import argparse
import re
from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    parsed = json.loads(result) if isinstance(result, str) else result
    # Unwrap the SQL result structure: [{"sql_id": 0, "result": [...actual rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if 'result' in parsed[0]:
            inner = parsed[0]['result']
            # Handle "No results returned" case
            if isinstance(inner, str):
                return []
            return inner
    return parsed if isinstance(parsed, list) else []


async def get_lab_results(manager, patient_id):
    """Get latest lab results relevant to SOFA score."""
    query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (test_item_name ILIKE '%PaO2%'
        OR test_item_name ILIKE '%pO2%'
        OR test_item_name ILIKE '%FiO2%'
        OR test_item_name ILIKE '%Platelet%'
        OR test_item_name ILIKE '%Bilirubin%'
        OR test_item_name ILIKE '%Creatinine%'
        OR test_item_name ILIKE '%Lactate%')
    ORDER BY report_time DESC
    """
    result = await execute_sql(manager, query)
    return result


async def get_vital_signs(manager, patient_id):
    """Get latest vital signs including urine output."""
    query = f"""
    SELECT vs_id, measure_time, urine_volume, systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY measure_time DESC
    """
    result = await execute_sql(manager, query)
    return result


async def get_vasopressor_orders(manager, patient_id):
    """Get current vasopressor medication orders."""
    query = f"""
    SELECT order_name, once_dose, dose_unit, frequency, usage,
           order_begin_time, order_end_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (order_name ILIKE '%norepinephrine%'
        OR order_name ILIKE '%dopamine%'
        OR order_name ILIKE '%epinephrine%'
        OR order_name ILIKE '%dobutamine%'
        OR order_name ILIKE '%levophed%'
        OR order_name ILIKE '%phenylephrine%'
        OR order_name ILIKE '%vasopressin%')
    ORDER BY order_begin_time DESC
    """
    result = await execute_sql(manager, query)
    return result


async def get_ventilator_orders(manager, patient_id):
    """Get ventilator/mechanical ventilation and respiratory support orders (including HFNC, NIV, CPAP, BiPAP)."""
    query = f"""
    SELECT order_name, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (order_name ILIKE '%ventilat%'
        OR order_name ILIKE '%mechanical%'
        OR order_name ILIKE '%intubat%'
        OR order_name ILIKE '%HFNC%'
        OR order_name ILIKE '%high-flow%'
        OR order_name ILIKE '%high flow%'
        OR order_name ILIKE '%NIV%'
        OR order_name ILIKE '%non-invasive%'
        OR order_name ILIKE '%noninvasive%'
        OR order_name ILIKE '%CPAP%'
        OR order_name ILIKE '%BiPAP%'
        OR order_name ILIKE '%BIPAP%'
        OR order_name ILIKE '%nasal cannula%'
        OR order_name ILIKE '%oxygen therapy%'
        OR order_name ILIKE '%O2 therapy%'
        OR order_name ILIKE '%venturi%'
        OR order_name ILIKE '%oxygen%')
    ORDER BY order_begin_time DESC
    """
    result = await execute_sql(manager, query)
    return result


async def get_admission_record(manager, patient_id):
    """Get admission record for additional context (GCS, MAP, FiO2, vasopressor doses, etc.)."""
    query = f"""
    SELECT physical_examination, intact_physical_examination, document_content,
           accessory_examination, present_illness
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY create_time DESC
    LIMIT 1
    """
    result = await execute_sql(manager, query)
    return result


def extract_all_text(admit_data):
    """Extract all relevant text from admission record data."""
    if not admit_data or len(admit_data) == 0:
        return ""
    texts = []
    row = admit_data[0]
    for key in ['document_content', 'physical_examination', 'intact_physical_examination',
                'accessory_examination', 'present_illness']:
        val = row.get(key, '') or ''
        texts.append(val)
    return ' '.join(texts)


def safe_float(value, default=None):
    """Safely convert a value to float."""
    if value is None:
        return default
    try:
        cleaned = re.sub(r'[^0-9.\-]', '', str(value))
        return float(cleaned) if cleaned else default
    except (ValueError, TypeError):
        return default


def extract_gcs(text):
    """Extract GCS value from text using regex, or infer from confusion/AMS indicators."""
    if not text:
        return None
    # Look for patterns like "GCS 13", "GCS of 13", "GCS ~13-14", "GCS = 13"
    # Handle ranges like "GCS ~13-14" by taking the lower value
    patterns = [
        r'GCS[^\d]*?(\d+)\s*[-–]\s*(\d+)',  # GCS ~13-14 -> take 13
        r'GCS[^\d]*?(\d+)',
        r'Glasgow[^\d]*?(\d+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            val = int(match.group(1))
            if 3 <= val <= 15:
                return val

    # Infer GCS from clinical descriptions of altered mental status
    text_lower = text.lower()
    # Severe: unresponsive, obtunded, comatose -> GCS ~6-8 (SOFA 3)
    # But exclude 'unresponsive' when used in hemodynamic context (e.g., 'unresponsive to fluids/resuscitation')
    has_neuro_unresponsive = False
    if 'unresponsive' in text_lower:
        # Remove hemodynamic uses of 'unresponsive' before checking
        neuro_text = text_lower
        for phrase in ['unresponsive to fluid', 'unresponsive to resuscitation', 'unresponsive to volume',
                       'unresponsive to vasopressor', 'unresponsive to pressor']:
            neuro_text = neuro_text.replace(phrase, 'RESPONSIVE_TO_FLUID')  # neutral placeholder
        if 'unresponsive' in neuro_text:
            has_neuro_unresponsive = True
    # Use regex word boundaries for 'coma' to avoid false match inside 'community'
    coma_word_match = bool(re.search(r'\bcoma\b', text_lower))
    if has_neuro_unresponsive or any(kw in text_lower for kw in ['comatose', 'obtunded', 'no verbal response', 'no motor response']) or coma_word_match:
        return 6
    # Moderate: lethargic, somnolent, difficult to arouse -> GCS ~10-12 (SOFA 2)
    if any(kw in text_lower for kw in ['lethargic', 'somnolent', 'difficult to arouse', 'minimally responsive', 'stupor']):
        return 10
    # Mild: confused, disoriented, altered mental status -> GCS ~13-14 (SOFA 1)
    if any(kw in text_lower for kw in ['confus', 'disorient', 'altered mental status', 'altered mental status', 'ams', 'deliri', 'agitat', 'somnolent', 'drowsi']):
        return 13

    return None


def extract_fio2_from_text(text):
    """Extract FiO2 value from clinical text."""
    if not text:
        return None
    # Patterns: "FiO2 1.0", "FiO2 100%", "FiO2 of 0.6", "FIO2 60%"
    # Try fraction first (0.x to 1.0)
    match = re.search(r'FiO2[^\d]*?(0\.\d+|1\.0)\b', text, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        return val * 100  # Convert fraction to percent
    # Try percentage
    match = re.search(r'FiO2[^\d]*?(\d+)\s*%', text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    # Try just a number after FiO2 that could be percent
    match = re.search(r'FiO2[^\d]*?(\d{2,3})\b', text, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        if 21 <= val <= 100:
            return val
    return None


def extract_pao2_from_text(text):
    """Extract PaO2/pO2 value from clinical text (e.g., ABG results)."""
    if not text:
        return None
    # Patterns: "pO2 60 mmHg", "PaO2 60 mmHg", "pO2 of 60", "pO2 = 60"
    match = re.search(r'[Pp][Aa]?O2[^\d]*?(\d+(?:\.\d+)?)', text, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        if 20 <= val <= 600:  # Reasonable PaO2 range
            return val
    return None


def extract_map_from_text(text):
    """Extract MAP value from clinical text."""
    if not text:
        return None
    # Patterns: "MAP 64 mmHg", "MAP = 64"
    match = re.search(r'MAP[^\d]*?(\d+(?:\.\d+)?)', text, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        if 20 <= val <= 200:
            return val
    return None


def extract_vasopressor_doses(text):
    """Extract vasopressor names and doses from clinical text."""
    vasopressors = []
    if not text:
        return vasopressors

    # Norepinephrine dose: "norepinephrine 0.08 mcg/kg/min"
    match = re.search(r'norepinephrine[^\d]*?(\d+\.?\d*)\s*mcg/kg/min', text, re.IGNORECASE)
    if match:
        vasopressors.append({'name': 'norepinephrine', 'dose_mcg_kg_min': float(match.group(1)), 'active': True})

    # Levophed dose
    match = re.search(r'levophed[^\d]*?(\d+\.?\d*)\s*mcg/kg/min', text, re.IGNORECASE)
    if match:
        vasopressors.append({'name': 'norepinephrine', 'dose_mcg_kg_min': float(match.group(1)), 'active': True})

    # Epinephrine dose (exclude norepinephrine with negative lookbehind)
    match = re.search(r'(?<!nor)epinephrine[^\d]*?(\d+\.?\d*)\s*mcg/kg/min', text, re.IGNORECASE)
    if match:
        vasopressors.append({'name': 'epinephrine', 'dose_mcg_kg_min': float(match.group(1)), 'active': True})

    # Dopamine dose
    match = re.search(r'dopamine[^\d]*?(\d+\.?\d*)\s*mcg/kg/min', text, re.IGNORECASE)
    if match:
        vasopressors.append({'name': 'dopamine', 'dose_mcg_kg_min': float(match.group(1)), 'active': True})

    # Dobutamine dose
    match = re.search(r'dobutamine[^\d]*?(\d+\.?\d*)\s*mcg/kg/min', text, re.IGNORECASE)
    if match:
        vasopressors.append({'name': 'dobutamine', 'dose_mcg_kg_min': float(match.group(1)), 'active': True})

    # Phenylephrine dose
    match = re.search(r'phenylephrine[^\d]*?(\d+\.?\d*)\s*mcg/kg/min', text, re.IGNORECASE)
    if match:
        vasopressors.append({'name': 'phenylephrine', 'dose_mcg_kg_min': float(match.group(1)), 'active': True})

    return vasopressors


def extract_urine_output_period(text):
    """Extract urine output info from text."""
    if not text:
        return None, None
    # Patterns: "650 mL/24 h", "urine output 650 mL/day", "urine ~650 mL/24 h"
    match = re.search(r'(?:urine|uo|output)[^\d]*?(\d+(?:\.\d+)?)\s*mL\s*/\s*(\d+)\s*h', text, re.IGNORECASE)
    if match:
        return float(match.group(1)), int(match.group(2))
    match = re.search(r'(\d+(?:\.\d+)?)\s*mL\s*/\s*(\d+)\s*h', text, re.IGNORECASE)
    if match:
        return float(match.group(1)), int(match.group(2))
    return None, None


def calc_respiration_score(pao2, fio2_percent, on_respiratory_support=True):
    """Calculate SOFA respiration sub-score based on PaO2/FiO2 ratio."""
    if pao2 is None:
        if fio2_percent is None:
            return 0, "Insufficient data for PaO2/FiO2"
        else:
            return 0, f"FiO2 = {fio2_percent}% but PaO2 not available; cannot compute P/F ratio"

    # If FiO2 is missing but patient is on ventilator, estimate FiO2 at 40% (minimum for intubated patients)
    if fio2_percent is None and pao2 is not None:
        if on_respiratory_support:
            fio2_percent = 40.0  # Conservative estimate: minimum FiO2 for intubated patients
        else:
            # Non-ventilated patient likely on room air (FiO2 21%)
            fio2_percent = 21.0

    fio2_fraction = fio2_percent / 100.0
    pf_ratio = pao2 / fio2_fraction

    if pf_ratio >= 400:
        return 0, f"PaO2/FiO2 = {pf_ratio:.0f} (≥400)"
    elif pf_ratio >= 300:
        return 1, f"PaO2/FiO2 = {pf_ratio:.0f} (<400)"
    elif pf_ratio >= 200:
        if on_respiratory_support:
            return 2, f"PaO2/FiO2 = {pf_ratio:.0f} (<300, on ventilatory support)"
        else:
            return 2, f"PaO2/FiO2 = {pf_ratio:.0f} (<300)"
    elif pf_ratio >= 100:
        if on_respiratory_support:
            return 3, f"PaO2/FiO2 = {pf_ratio:.0f} (<200, with respiratory support)"
        else:
            return 2, f"PaO2/FiO2 = {pf_ratio:.0f} (<300)"
    else:
        if on_respiratory_support:
            return 4, f"PaO2/FiO2 = {pf_ratio:.0f} (<100, with respiratory support)"
        else:
            return 3, f"PaO2/FiO2 = {pf_ratio:.0f} (<200)"


def calc_coagulation_score(platelets):
    """Calculate SOFA coagulation sub-score based on platelet count."""
    if platelets is None:
        return 0, "Insufficient data"

    if platelets >= 150:
        return 0, f"Platelets = {platelets} (≥150)"
    elif platelets >= 100:
        return 1, f"Platelets = {platelets} (<150)"
    elif platelets >= 50:
        return 2, f"Platelets = {platelets} (<100)"
    elif platelets >= 20:
        return 3, f"Platelets = {platelets} (<50)"
    else:
        return 4, f"Platelets = {platelets} (<20)"


def calc_liver_score(bilirubin):
    """Calculate SOFA liver sub-score based on bilirubin (mg/dL)."""
    if bilirubin is None:
        return 0, "Insufficient data"

    if bilirubin < 1.2:
        return 0, f"Bilirubin = {bilirubin} (<1.2)"
    elif bilirubin < 2.0:
        return 1, f"Bilirubin = {bilirubin} (1.2-1.9)"
    elif bilirubin < 6.0:
        return 2, f"Bilirubin = {bilirubin} (2.0-5.9)"
    elif bilirubin < 12.0:
        return 3, f"Bilirubin = {bilirubin} (6.0-11.9)"
    else:
        return 4, f"Bilirubin = {bilirubin} (≥12.0)"


def calc_cardiovascular_score(map_val, vasopressors):
    """Calculate SOFA cardiovascular sub-score based on MAP and vasopressors.

    vasopressors is a list of dicts with keys: name, dose_mcg_kg_min, active
    """
    norepi_dose = 0
    epi_dose = 0
    dopa_dose = 0
    on_dobutamine = False
    has_any_vasopressor = False

    for vp in vasopressors:
        name = vp.get('name', '').lower()
        dose = vp.get('dose_mcg_kg_min', 0) or 0
        active = vp.get('active', True)
        if not active:
            continue

        if 'norepinephrine' in name or 'levophed' in name:
            norepi_dose = max(norepi_dose, dose)
            has_any_vasopressor = True
        elif 'epinephrine' in name:
            epi_dose = max(epi_dose, dose)
            has_any_vasopressor = True
        elif 'dopamine' in name:
            dopa_dose = max(dopa_dose, dose)
            has_any_vasopressor = True
        elif 'dobutamine' in name:
            on_dobutamine = True
            has_any_vasopressor = True

    # Score determination (highest applicable score)
    if dopa_dose > 15 or epi_dose > 0.1 or norepi_dose > 0.1:
        detail_parts = []
        if norepi_dose > 0.1:
            detail_parts.append(f"Norepinephrine {norepi_dose} mcg/kg/min (>0.1)")
        if epi_dose > 0.1:
            detail_parts.append(f"Epinephrine {epi_dose} mcg/kg/min (>0.1)")
        if dopa_dose > 15:
            detail_parts.append(f"Dopamine {dopa_dose} mcg/kg/min (>15)")
        return 4, "; ".join(detail_parts)
    elif dopa_dose > 5 or (epi_dose > 0 and epi_dose <= 0.1) or (norepi_dose > 0 and norepi_dose <= 0.1):
        detail_parts = []
        if 0 < norepi_dose <= 0.1:
            detail_parts.append(f"Norepinephrine {norepi_dose} mcg/kg/min (≤0.1)")
        if 0 < epi_dose <= 0.1:
            detail_parts.append(f"Epinephrine {epi_dose} mcg/kg/min (≤0.1)")
        if 5 < dopa_dose <= 15:
            detail_parts.append(f"Dopamine {dopa_dose} mcg/kg/min (>5, ≤15)")
        return 3, "; ".join(detail_parts)
    elif dopa_dose > 0 or on_dobutamine:
        detail_parts = []
        if dopa_dose > 0:
            detail_parts.append(f"Dopamine {dopa_dose} mcg/kg/min (≤5)")
        if on_dobutamine:
            detail_parts.append("Dobutamine (any dose)")
        return 2, "; ".join(detail_parts)
    elif has_any_vasopressor:
        # Active vasopressor order but dose unknown - give minimum score of 3
        # since any vasopressor requirement indicates at least moderate cardiovascular dysfunction
        detail_parts = []
        for vp in vasopressors:
            if vp.get('active', True):
                detail_parts.append(f"{vp.get('name', 'Unknown vasopressor')} (dose not specified)")
        return 3, "; ".join(detail_parts)
    elif map_val is not None and map_val < 70:
        return 1, f"MAP = {map_val:.0f} mmHg (<70)"
    else:
        map_str = f"MAP = {map_val:.0f} mmHg (≥70)" if map_val else "MAP not available, no vasopressors"
        return 0, map_str


def calc_cns_score(gcs):
    """Calculate SOFA CNS sub-score based on Glasgow Coma Scale."""
    if gcs is None:
        return 0, "Insufficient data (GCS not available)"

    if gcs >= 15:
        return 0, f"GCS = {gcs} (15)"
    elif gcs >= 13:
        return 1, f"GCS = {gcs} (13-14)"
    elif gcs >= 10:
        return 2, f"GCS = {gcs} (10-12)"
    elif gcs >= 6:
        return 3, f"GCS = {gcs} (6-9)"
    else:
        return 4, f"GCS = {gcs} (<6)"


def calc_renal_score(creatinine, urine_output_ml_day=None):
    """Calculate SOFA renal sub-score based on creatinine and/or urine output.
    Takes the worst score between creatinine and urine output criteria.
    """
    cr_score = 0
    cr_detail = ""
    uo_score = 0
    uo_detail = ""

    if creatinine is not None:
        if creatinine < 1.2:
            cr_score = 0
            cr_detail = f"Creatinine = {creatinine} (<1.2)"
        elif creatinine < 2.0:
            cr_score = 1
            cr_detail = f"Creatinine = {creatinine} (1.2-1.9)"
        elif creatinine < 3.5:
            cr_score = 2
            cr_detail = f"Creatinine = {creatinine} (2.0-3.4)"
        elif creatinine < 5.0:
            cr_score = 3
            cr_detail = f"Creatinine = {creatinine} (3.5-4.9)"
        else:
            cr_score = 4
            cr_detail = f"Creatinine = {creatinine} (≥5.0)"

    if urine_output_ml_day is not None:
        if urine_output_ml_day >= 500:
            uo_score = 0
            uo_detail = f"Urine output = {urine_output_ml_day} mL/day (≥500)"
        elif urine_output_ml_day >= 200:
            uo_score = 3
            uo_detail = f"Urine output = {urine_output_ml_day} mL/day (<500, ≥200)"
        else:
            uo_score = 4
            uo_detail = f"Urine output = {urine_output_ml_day} mL/day (<200)"

    final_score = max(cr_score, uo_score)
    details = []
    if cr_detail:
        details.append(cr_detail)
    if uo_detail:
        details.append(uo_detail)
    detail_str = "; ".join(details) if details else "Insufficient data"

    return final_score, detail_str


def interpret_sofa(score):
    """Provide interpretation of the total SOFA score."""
    if score <= 6:
        return "Low organ dysfunction; ICU mortality ~10%"
    elif score <= 9:
        return "Moderate organ dysfunction; ICU mortality ~15-20%"
    elif score <= 12:
        return "Severe organ dysfunction; ICU mortality ~40-50%"
    elif score <= 14:
        return "Very severe organ dysfunction; ICU mortality ~50-80%"
    else:
        return "Extremely severe organ dysfunction; ICU mortality >80%"


async def calculate_sofa(patient_id):
    """Main function to calculate SOFA score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch all data
        lab_data = await get_lab_results(manager, patient_id)
        vitals_data = await get_vital_signs(manager, patient_id)
        vasopressor_data = await get_vasopressor_orders(manager, patient_id)
        vent_data = await get_ventilator_orders(manager, patient_id)
        admit_data = await get_admission_record(manager, patient_id)

        # Combine all text from admission record for extraction
        all_text = extract_all_text(admit_data)

        # Parse lab values - handle multiple possible test_item_name variants
        # Collect ALL values for each parameter so we can pick the worst (most SOFA-relevant)
        lab_all_values = {
            'pao2': [], 'fio2': [], 'platelets': [], 'bilirubin': [],
            'creatinine': [], 'lactate': []
        }
        for row in lab_data:
            item_name = row.get('test_item_name', '')
            test_result = row.get('test_result')
            if item_name and test_result is not None:
                if 'pao2' in item_name.lower() or 'po2' in item_name.lower():
                    val = safe_float(test_result)
                    if val is not None:
                        lab_all_values['pao2'].append(val)
                elif 'fio2' in item_name.lower():
                    fio2_raw = safe_float(test_result)
                    if fio2_raw is not None:
                        # Convert fraction (0-1) to percentage (0-100)
                        if fio2_raw <= 1.0:
                            fio2_raw = fio2_raw * 100
                        lab_all_values['fio2'].append(fio2_raw)
                elif 'platelet' in item_name.lower():
                    val = safe_float(test_result)
                    if val is not None:
                        lab_all_values['platelets'].append(val)
                elif 'bilirubin' in item_name.lower():
                    bilirubin_val = safe_float(test_result)
                    item_lower = item_name.lower()
                    if bilirubin_val is not None:
                        # Prioritize Total Bilirubin over Indirect/Direct
                        if 'total' in item_lower or item_lower in ('bilirubin', 'tbil'):
                            lab_all_values['bilirubin_total'] = lab_all_values.get('bilirubin_total', [])
                            lab_all_values['bilirubin_total'].append(bilirubin_val)
                        else:
                            lab_all_values['bilirubin'].append(bilirubin_val)
                elif 'creatinine' in item_name.lower():
                    val = safe_float(test_result)
                    if val is not None:
                        lab_all_values['creatinine'].append(val)
                elif 'lactate' in item_name.lower():
                    val = safe_float(test_result)
                    if val is not None:
                        lab_all_values['lactate'].append(val)

        # Select worst values for SOFA scoring:
        # - PaO2: lowest (worst oxygenation)
        # - FiO2: highest (worst when combined with low PaO2 for P/F ratio)
        # - Platelets: lowest (worst coagulation)
        # - Bilirubin: highest (worst liver function); prefer total bilirubin
        # - Creatinine: highest (worst renal function)
        # - Lactate: highest (worst perfusion)
        lab_values = {}
        lab_values['pao2'] = min(lab_all_values['pao2']) if lab_all_values['pao2'] else None
        lab_values['fio2'] = max(lab_all_values['fio2']) if lab_all_values['fio2'] else None
        lab_values['platelets'] = min(lab_all_values['platelets']) if lab_all_values['platelets'] else None
        # Prefer total bilirubin if available, otherwise use any bilirubin
        bilirubin_total_list = lab_all_values.get('bilirubin_total', [])
        if bilirubin_total_list:
            lab_values['bilirubin'] = max(bilirubin_total_list)
        elif lab_all_values['bilirubin']:
            lab_values['bilirubin'] = max(lab_all_values['bilirubin'])
        else:
            lab_values['bilirubin'] = None
        lab_values['creatinine'] = max(lab_all_values['creatinine']) if lab_all_values['creatinine'] else None
        lab_values['lactate'] = max(lab_all_values['lactate']) if lab_all_values['lactate'] else None

        pao2 = lab_values.get('pao2')
        fio2_percent = lab_values.get('fio2')
        platelets = lab_values.get('platelets')
        bilirubin = lab_values.get('bilirubin')
        creatinine = lab_values.get('creatinine')
        lactate = lab_values.get('lactate')

        # Extract FiO2 from text if not in labs
        if fio2_percent is None:
            fio2_percent = extract_fio2_from_text(all_text)

        # Safety net: ensure FiO2 is in percentage form (0-100), not fraction (0-1)
        # FiO2 should never be below 21 (room air)
        if fio2_percent is not None and fio2_percent < 21:
            fio2_percent = fio2_percent * 100

        # Extract PaO2 from text if not in labs (e.g., ABG in accessory_examination)
        if pao2 is None:
            pao2 = extract_pao2_from_text(all_text)

        # Determine if on respiratory support (ventilator, HFNC, NIV, CPAP, BiPAP, etc.)
        on_respiratory_support = False
        # Check order_inpatient
        if vent_data and len(vent_data) > 0:
            for row in vent_data:
                order_name = (row.get('order_name', '') or '').lower()
                order_state = (row.get('order_state_name', '') or '').lower()
                if order_state in ('active', 'in progress'):
                    resp_keywords = ['ventilat', 'mechanical', 'intubat', 'hfnc', 'high-flow', 'high flow',
                                     'niv', 'non-invasive', 'noninvasive', 'cpap', 'bipap',
                                     'nasal cannula', 'oxygen therapy', 'o2 therapy',
                                     'venturi', 'oxygen']
                    if any(kw in order_name for kw in resp_keywords):
                        on_respiratory_support = True
                        break
        # Also check admission record text
        if not on_respiratory_support:
            text_lower = all_text.lower()
            resp_text_keywords = ['intubat', 'mechanical ventilat', 'ventilator', 'mv ', 'mechanical ventilation',
                                  'hfnc', 'high-flow nasal cannula', 'high flow nasal cannula',
                                  'niv', 'non-invasive ventilat', 'noninvasive ventilat',
                                  'cpap', 'bipap', 'high-flow o', 'high flow o',
                                  'nasal cannula', 'non-rebreather', 'nonrebreather',
                                  'face mask', 'venturi', 'ventimask',
                                  'via venturi', 'on fio2', 'on o2', 'supplemental oxygen',
                                  'o2 via', 'oxygen via']
            if any(kw in text_lower for kw in resp_text_keywords):
                on_respiratory_support = True

        # Parse vital signs
        urine_output_raw = None
        map_val = None
        for row in vitals_data:
            uo = row.get('urine_volume')
            if uo is not None and urine_output_raw is None:
                urine_output_raw = safe_float(uo)
            sbp = safe_float(row.get('systolic_pressure'))
            dbp = safe_float(row.get('diastolic_pressure'))
            if sbp and dbp and map_val is None:
                map_val = (sbp + 2 * dbp) / 3

        # If MAP not computable from vitals, try admission text
        if map_val is None:
            map_val = extract_map_from_text(all_text)

        # Determine urine output per day
        urine_output_ml_day = None

        # First try to extract from admission record text
        uo_text_val, uo_period_h = extract_urine_output_period(all_text)
        if uo_text_val is not None and uo_period_h is not None and uo_period_h > 0:
            # Extrapolate to 24h
            urine_output_ml_day = round((uo_text_val / uo_period_h) * 24, 1)
        elif urine_output_raw is not None:
            # Try to parse urine_volume string from vital_signs (may contain units like '180 mL/24 h')
            uo_raw_str = str(urine_output_raw) if urine_output_raw is not None else ''
            # Get the original string from vital_signs before safe_float conversion
            uo_vs_val, uo_vs_period = extract_urine_output_period(uo_raw_str)
            if uo_vs_val is not None and uo_vs_period is not None and uo_vs_period > 0:
                urine_output_ml_day = round((uo_vs_val / uo_vs_period) * 24, 1)
            else:
                # Also try the raw string from vital_signs directly (before safe_float)
                # urine_output_raw came from safe_float which mangles strings like '180 mL/24 h'
                # Re-extract from the original vital_signs data
                for row in vitals_data:
                    uo_orig = row.get('urine_volume')
                    if uo_orig is not None:
                        uo_orig_str = str(uo_orig)
                        uo_vs_val2, uo_vs_period2 = extract_urine_output_period(uo_orig_str)
                        if uo_vs_val2 is not None and uo_vs_period2 is not None and uo_vs_period2 > 0:
                            urine_output_ml_day = round((uo_vs_val2 / uo_vs_period2) * 24, 1)
                            break
                        else:
                            # Plain number without units - assume it's already mL/day or mL/24h
                            parsed = safe_float(uo_orig)
                            if parsed is not None:
                                urine_output_ml_day = parsed
                                break

        # Parse vasopressor data
        vasopressors = []

        # First, try to get doses from admission record text
        text_vasopressors = extract_vasopressor_doses(all_text)
        if text_vasopressors:
            vasopressors.extend(text_vasopressors)

        # Then check order_inpatient for vasopressor orders
        for row in vasopressor_data:
            order_name = row.get('order_name', '')
            dose = row.get('once_dose')
            dose_unit = row.get('dose_unit', '') or ''
            order_state = row.get('order_state_name', '')
            end_time = row.get('order_end_time')

            # For SOFA scoring, include all vasopressor use during the stay
            # (not just currently active orders), since SOFA captures worst organ dysfunction
            is_active = True

            # Check if this vasopressor is already captured from text
            name_lower = order_name.lower()
            already_captured = False
            for vp in vasopressors:
                vp_name = vp.get('name', '').lower()
                if (vp_name in name_lower) or (name_lower in vp_name):
                    already_captured = True
                    break

            if not already_captured:
                dose_val = safe_float(dose)
                dose_mcg_kg_min = dose_val if dose_val and 'mcg/kg/min' in str(dose_unit) else 0
                # If dose not in once_dose/dose_unit, try extracting from order_name
                if dose_mcg_kg_min == 0:
                    name_dose_match = re.search(r'(\d+\.?\d*)\s*mcg/kg/min', order_name, re.IGNORECASE)
                    if name_dose_match:
                        dose_mcg_kg_min = float(name_dose_match.group(1))
                vasopressors.append({
                    'name': order_name,
                    'dose_mcg_kg_min': dose_mcg_kg_min,
                    'active': is_active
                })

        # Parse GCS from admission record text
        gcs = extract_gcs(all_text)

        # Calculate each subscore
        resp_score, resp_detail = calc_respiration_score(pao2, fio2_percent, on_respiratory_support)
        coag_score, coag_detail = calc_coagulation_score(platelets)
        liver_score, liver_detail = calc_liver_score(bilirubin)
        cv_score, cv_detail = calc_cardiovascular_score(map_val, vasopressors)
        cns_score, cns_detail = calc_cns_score(gcs)
        renal_score, renal_detail = calc_renal_score(creatinine, urine_output_ml_day)

        total_sofa = resp_score + coag_score + liver_score + cv_score + cns_score + renal_score

        # Build result
        result = {
            "patient_id": patient_id,
            "sofa_score": total_sofa,
            "respiration_score": resp_score,
            "respiration_detail": resp_detail,
            "coagulation_score": coag_score,
            "coagulation_detail": coag_detail,
            "liver_score": liver_score,
            "liver_detail": liver_detail,
            "cardiovascular_score": cv_score,
            "cardiovascular_detail": cv_detail,
            "cns_score": cns_score,
            "cns_detail": cns_detail,
            "renal_score": renal_score,
            "renal_detail": renal_detail,
            "raw_values": {
                "PaO2": pao2,
                "FiO2_percent": fio2_percent,
                "on_respiratory_support": on_respiratory_support,
                "PaO2_FiO2_ratio": round(pao2 / (fio2_percent / 100.0), 1) if pao2 and fio2_percent else None,
                "platelets": platelets,
                "bilirubin": bilirubin,
                "MAP": round(map_val, 1) if map_val else None,
                "GCS": gcs,
                "creatinine": creatinine,
                "urine_output_ml_day": urine_output_ml_day,
                "lactate": lactate
            },
            "interpretation": interpret_sofa(total_sofa)
        }

        print(json.dumps(result, indent=2, ensure_ascii=False))
        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description='Calculate SOFA Score for a patient')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    asyncio.run(calculate_sofa(args.patient_id))


if __name__ == '__main__':
    main()