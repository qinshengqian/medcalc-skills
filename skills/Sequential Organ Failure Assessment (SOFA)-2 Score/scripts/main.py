#!/usr/bin/env python3
"""
Sequential Organ Failure Assessment (SOFA)-2 Score Calculator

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
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    elif isinstance(result, list):
        parsed = result
    else:
        return []

    # Handle MCP SQL format: [{'sql_id': 0, 'result': [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            return []
        # Already a flat list of records
        return parsed
    return []


async def get_lab_results(manager, patient_id):
    """Get latest lab results relevant to SOFA score."""
    query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (test_item_name ILIKE '%PaO2%'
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


async def get_admission_record(manager, patient_id):
    """Get admission record for GCS, MAP, FiO2, ventilation status, and urine output context."""
    query = f"""
    SELECT physical_examination, intact_physical_examination, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY create_time DESC
    LIMIT 1
    """
    result = await execute_sql(manager, query)
    return result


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
    """Extract GCS value from text using regex."""
    if not text:
        return None
    patterns = [
        r'GCS[\s:=~]*?(\d+)',
        r'Glasgow[\s:=~]*?(\d+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            val = int(match.group(1))
            if 3 <= val <= 15:
                return val
    return None


def extract_map_value(text):
    """Extract MAP value from text using regex."""
    if not text:
        return None
    match = re.search(r'MAP[\s:=~]*?(\d+(?:\.\d+)?)', text, re.IGNORECASE)
    if match:
        val = float(match.group(1))
        if 20 <= val <= 200:
            return val
    return None


def extract_fio2(text):
    """Extract FiO2 value from text. Returns as percentage (e.g., 50 for 0.50)."""
    if not text:
        return None
    # Pattern: FiO2 0.50 or FiO2 50% or FiO2 50
    patterns = [
        r'FiO2[\s:=~]*?(\d+\.?\d*)\s*%',
        r'FiO2[\s:=~]*?(0\.\d+)',
        r'FiO2[\s:=~]*?(\d+)\s*$',
    ]
    for i, pattern in enumerate(patterns):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            val = float(match.group(1))
            if i == 1:  # Fraction form (0.xx)
                return val * 100
            return val
    return None


def extract_norepinephrine_dose(text):
    """Extract norepinephrine dose in mcg/kg/min from text."""
    if not text:
        return None
    # Pattern: norepinephrine 0.06 mcg/kg/min
    match = re.search(r'norepinephrine[\s\w]*?(\d+\.?\d*)\s*mcg/kg/min', text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    return None


def calc_respiration_score(pao2, fio2_percent, on_ventilator=True):
    """Calculate SOFA respiration sub-score based on PaO2/FiO2 ratio."""
    if pao2 is None or fio2_percent is None:
        return 0, "Insufficient data"

    fio2_fraction = fio2_percent / 100.0
    pf_ratio = pao2 / fio2_fraction

    if pf_ratio >= 400:
        return 0, f"PaO2/FiO2 = {pf_ratio:.0f} (≥400)"
    elif pf_ratio >= 300:
        return 1, f"PaO2/FiO2 = {pf_ratio:.0f} (<400)"
    elif pf_ratio >= 200:
        if on_ventilator:
            return 2, f"PaO2/FiO2 = {pf_ratio:.0f} (<300, on ventilatory support)"
        else:
            return 2, f"PaO2/FiO2 = {pf_ratio:.0f} (<300)"
    elif pf_ratio >= 100:
        if on_ventilator:
            return 3, f"PaO2/FiO2 = {pf_ratio:.0f} (<200, with respiratory support)"
        else:
            return 2, f"PaO2/FiO2 = {pf_ratio:.0f} (<300)"
    else:
        if on_ventilator:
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

    for vp in vasopressors:
        name = vp.get('name', '').lower()
        dose = vp.get('dose_mcg_kg_min', 0) or 0
        active = vp.get('active', True)
        if not active:
            continue

        if 'norepinephrine' in name or 'levophed' in name:
            norepi_dose = max(norepi_dose, dose)
        elif 'epinephrine' in name:
            epi_dose = max(epi_dose, dose)
        elif 'dopamine' in name:
            dopa_dose = max(dopa_dose, dose)
        elif 'dobutamine' in name:
            on_dobutamine = True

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
    elif dopa_dose > 5 or epi_dose > 0 or norepi_dose > 0:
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
    elif map_val is not None and map_val < 70:
        return 1, f"MAP = {map_val} mmHg (<70)"
    else:
        map_str = f"MAP = {map_val} mmHg (≥70)" if map_val else "MAP not available, no vasopressors"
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

    # Creatinine-based scoring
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

    # Urine output-based scoring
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

    # Take the worst score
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
        admit_data = await get_admission_record(manager, patient_id)

        # Parse lab values - take the most recent for each test
        lab_values = {}
        for row in lab_data:
            item_name = row.get('test_item_name', '')
            test_result = row.get('test_result')
            # Normalize item names
            normalized = item_name.strip()
            if normalized not in lab_values:  # Take first (most recent)
                lab_values[normalized] = safe_float(test_result)

        pao2 = lab_values.get('PaO2')

        # Case-insensitive FiO2 lookup
        fio2_percent = None
        for key in lab_values:
            if 'fio2' in key.lower():
                fio2_percent = lab_values[key]
                break
        # Fix: If FiO2 is stored as a fraction (e.g., 0.5 instead of 50), convert to percentage
        if fio2_percent is not None and fio2_percent <= 1.0:
            fio2_percent = fio2_percent * 100.0

        # Case-insensitive platelet lookup
        platelets = None
        for key in lab_values:
            if key.lower() in ('platelets', 'platelet count', 'plt', 'platelet'):
                platelets = lab_values[key]
                break

        # Case-insensitive bilirubin lookup
        bilirubin = None
        for key in lab_values:
            if 'bilirubin' in key.lower():
                bilirubin = lab_values[key]
                break

        creatinine = lab_values.get('Creatinine')

        # Case-insensitive lactate lookup
        lactate = None
        for key in lab_values:
            if 'lactate' in key.lower():
                lactate = lab_values[key]
                break

        # Parse admission record for supplementary data
        admit_text = ""
        intact_pe_text = ""
        doc_content = ""
        if admit_data and len(admit_data) > 0:
            admit_text = admit_data[0].get('physical_examination', '') or ''
            intact_pe_text = admit_data[0].get('intact_physical_examination', '') or ''
            doc_content = admit_data[0].get('document_content', '') or ''
        combined_text = admit_text + ' ' + intact_pe_text + ' ' + doc_content

        # Extract FiO2 from admission record if not in labs
        if fio2_percent is None:
            fio2_percent = extract_fio2(combined_text)

        # Determine if patient is on respiratory support (ventilator, HFNC, NIV, etc.)
        on_ventilator = False
        resp_support_keywords = [
            'intubat', 'mechanical ventilat', 'ventilator', 'on ventilator',
            'hfnc', 'high-flow nasal cannula', 'high flow nasal cannula',
            'high-flow oxygen', 'high flow oxygen',
            'niv', 'non-invasive ventilat', 'noninvasive ventilat',
            'bipap', 'cpap', 'nasal cannula',
            'oxygénateur', 'respiratory support'
        ]
        if any(kw in combined_text.lower() for kw in resp_support_keywords):
            on_ventilator = True

        # Extract GCS from admission record
        gcs = extract_gcs(intact_pe_text) or extract_gcs(admit_text) or extract_gcs(doc_content)

        # Extract MAP - first from admission record explicit MAP, then from vital signs
        map_val = extract_map_value(admit_text) or extract_map_value(doc_content)
        if map_val is None and vitals_data:
            for row in vitals_data:
                sbp = safe_float(row.get('systolic_pressure'))
                dbp = safe_float(row.get('diastolic_pressure'))
                if sbp and dbp:
                    map_val = round((sbp + 2 * dbp) / 3, 1)
                    break

        # Parse vasopressor data
        vasopressors = []
        norepi_dose_from_text = extract_norepinephrine_dose(doc_content)

        for row in vasopressor_data:
            order_name = row.get('order_name', '')
            dose = row.get('once_dose')
            dose_unit = row.get('dose_unit', '') or ''
            order_state = row.get('order_state_name', '')
            end_time = row.get('order_end_time')

            is_active = (order_state == 'Active') or (end_time is None)

            dose_val = safe_float(dose)
            dose_mcg_kg_min = 0
            if dose_val and 'mcg/kg/min' in str(dose_unit):
                dose_mcg_kg_min = dose_val
            elif dose_mcg_kg_min == 0 and norepi_dose_from_text and 'norepinephrine' in order_name.lower():
                dose_mcg_kg_min = norepi_dose_from_text

            vasopressors.append({
                'name': order_name,
                'dose_mcg_kg_min': dose_mcg_kg_min,
                'active': is_active
            })

        # If no vasopressor orders but text mentions norepinephrine dose
        if not vasopressors and norepi_dose_from_text:
            vasopressors.append({
                'name': 'Norepinephrine',
                'dose_mcg_kg_min': norepi_dose_from_text,
                'active': True
            })

        # Parse vital signs - get latest urine output
        urine_output_ml_day = None
        for row in vitals_data:
            uo = row.get('urine_volume')
            if uo is not None:
                urine_output_ml_day = safe_float(uo)
                break

        # If urine output found in document content
        if urine_output_ml_day is None:
            # Look for 'urine 3200 mL' pattern in document
            uo_match = re.search(r'urine\s+(\d+)\s*mL', combined_text, re.IGNORECASE)
            if uo_match:
                urine_output_ml_day = float(uo_match.group(1))

        # Calculate each subscore
        resp_score, resp_detail = calc_respiration_score(pao2, fio2_percent, on_ventilator)
        coag_score, coag_detail = calc_coagulation_score(platelets)
        liver_score, liver_detail = calc_liver_score(bilirubin)
        cv_score, cv_detail = calc_cardiovascular_score(map_val, vasopressors)
        cns_score_val, cns_detail = calc_cns_score(gcs)
        renal_score, renal_detail = calc_renal_score(creatinine, urine_output_ml_day)

        total_sofa = resp_score + coag_score + liver_score + cv_score + cns_score_val + renal_score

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
            "cns_score": cns_score_val,
            "cns_detail": cns_detail,
            "renal_score": renal_score,
            "renal_detail": renal_detail,
            "raw_values": {
                "PaO2": pao2,
                "FiO2_percent": fio2_percent,
                "on_ventilator": on_ventilator,
                "platelets": platelets,
                "bilirubin": bilirubin,
                "MAP": map_val,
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
    parser = argparse.ArgumentParser(description='Calculate SOFA-2 Score for a patient')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    asyncio.run(calculate_sofa(args.patient_id))


if __name__ == '__main__':
    main()
