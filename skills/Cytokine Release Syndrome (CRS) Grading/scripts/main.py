#!/usr/bin/env python3
"""
Cytokine Release Syndrome (CRS) Grading Calculator
Uses ASTCT consensus grading criteria.

Accepts patient_id and queries EHR data to determine CRS grade.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    # Parse result - result is a string that may contain JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            return parsed
        except json.JSONDecodeError:
            return result
    return result


async def get_vital_signs(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve the most recent vital signs for the patient.
    Merges data from recent readings so that non-null values from earlier
    readings fill in gaps in the most recent record.
    """
    sql = f"""
    SELECT temperature, systolic_pressure, diastolic_pressure,
           heart_rate, pulse, breathe, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 10
    """
    results = await query_sql(manager, sql)
    if not results:
        return {}
    if not isinstance(results, list):
        return results
    # Start with the most recent reading
    merged = dict(results[0])
    # Fill in missing (None) values from earlier readings
    for reading in results[1:]:
        for key, value in reading.items():
            if key == 'measure_time':
                continue
            if (merged.get(key) is None or merged.get(key) == '') and value is not None and value != '':
                merged[key] = value
    return merged


async def get_admission_record(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve admission record for clinical context."""
    sql = f"""
    SELECT chief_complaints, present_illness, physical_examination,
           accessory_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC
    LIMIT 1
    """
    results = await query_sql(manager, sql)
    if not results:
        return {}
    return results[0] if isinstance(results, list) else results


async def get_orders(manager: MCPManager, patient_id: str) -> list:
    """Retrieve medication and treatment orders for the patient."""
    sql = f"""
    SELECT order_name, order_type, drug_flag, usage, frequency,
           order_begin_time, order_state_name, order_advice
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    ORDER BY order_begin_time DESC
    """
    results = await query_sql(manager, sql)
    if not results:
        return []
    return results if isinstance(results, list) else [results]


async def get_lab_results(manager: MCPManager, patient_id: str) -> list:
    """Retrieve laboratory results for organ toxicity assessment."""
    sql = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    """
    results = await query_sql(manager, sql)
    if not results:
        return []
    return results if isinstance(results, list) else [results]


async def get_exam_reports(manager: MCPManager, patient_id: str) -> list:
    """Retrieve examination reports."""
    sql = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    """
    results = await query_sql(manager, sql)
    if not results:
        return []
    return results if isinstance(results, list) else [results]


def assess_fever(temperature_str: str) -> tuple:
    """Assess fever severity for CRS grading.
    Returns (fever_present, fever_description).
    ASTCT: Fever is temperature >= 38.0°C.
    """
    try:
        temp = float(temperature_str)
    except (ValueError, TypeError):
        return False, "Temperature not available"

    if temp >= 38.0:
        return True, f"Fever present: {temp}°C (≥38.0°C)"
    else:
        return False, f"No fever: {temp}°C (<38.0°C)"


def assess_hypotension(systolic_str: str, diastolic_str: str,
                        orders: list, physical_exam: str,
                        present_illness: str) -> tuple:
    """Assess hypotension for CRS grading.
    Returns (grade, description).
    Grade 0: No hypotension
    Grade 2: Responds to IV fluids (no vasopressors needed)
    Grade 3: Requires vasopressor(s) (e.g., norepinephrine, dopamine, epinephrine, vasopressin, phenylephrine)
    Grade 4: Requires multiple vasopressors AND vasopressors for >24h
    """
    # Check for vasopressor use in orders
    vasopressor_keywords = [
        'norepinephrine', 'levophed', 'dopamine', 'epinephrine',
        'vasopressin', 'phenylephrine', 'neosynephrine', 'angiotensin',
        'vasopressor', 'pressors'
    ]
    vasopressors_found = []
    for order in orders:
        order_name = str(order.get('order_name', '')).lower()
        order_advice = str(order.get('order_advice', '')).lower()
        for kw in vasopressor_keywords:
            if kw in order_name or kw in order_advice:
                vasopressors_found.append(order.get('order_name', 'Unknown'))
                break

    # Check for fluid resuscitation in orders
    fluid_keywords = ['sodium chloride', 'normal saline', 'lactated ringer', 'fluid bolus', 'ns bolus']
    fluid_resuscitation = False
    for order in orders:
        order_name = str(order.get('order_name', '')).lower()
        usage = str(order.get('usage', '')).lower()
        for kw in fluid_keywords:
            if kw in order_name:
                if 'bolus' in order_name or 'bolus' in usage:
                    fluid_resuscitation = True
                    break

    # Check clinical documentation for hypotension context
    clinical_text = f"{physical_exam or ''} {present_illness or ''}".lower()
    hypotension_mentioned = any(
        kw in clinical_text
        for kw in ['hypotension', 'hypotensive', 'low blood pressure', 'low bp', 'improved with fluids', 'fluid responsive']
    )

    # Calculate MAP if available
    map_value = None
    try:
        sbp = float(systolic_str)
        dbp = float(diastolic_str)
        map_value = dbp + (sbp - dbp) / 3
    except (ValueError, TypeError):
        pass

    # Determine grade
    if len(vasopressors_found) >= 2:
        # Check if vasopressors >24h (would need more data; default to Grade 3 unless documented >24h)
        return 3, f"Hypotension requiring multiple vasopressors: {', '.join(vasopressors_found)}"
    elif len(vasopressors_found) == 1:
        return 3, f"Hypotension requiring vasopressor: {vasopressors_found[0]}"
    elif hypotension_mentioned or (map_value is not None and map_value < 65) or fluid_resuscitation:
        if fluid_resuscitation and len(vasopressors_found) == 0:
            return 2, f"Hypotension responding to IV fluid resuscitation (no vasopressors needed; MAP {'%.0f' % map_value if map_value else 'N/A'} mmHg)"
        else:
            return 2, f"Hypotension present, responsive to IV fluids (MAP {'%.0f' % map_value if map_value else 'N/A'} mmHg)"
    elif map_value is not None and map_value >= 65:
        return 0, f"No hypotension (MAP {'%.0f' % map_value} mmHg)"
    else:
        return 0, "No hypotension documented"


def assess_hypoxia(physical_exam: str, present_illness: str,
                    orders: list, exam_reports: list) -> tuple:
    """Assess hypoxia for CRS grading.
    Returns (grade, description).
    Grade 0: No hypoxia
    Grade 2: Requires low-flow O2 (≤6L/min nasal cannula) or blow-by
    Grade 3: Requires high-flow O2, facemask, non-rebreather, Venturi (FiO2 ≥40%)
    Grade 4: Requires positive pressure (CPAP, BiPAP, intubation/mechanical ventilation)
    """
    clinical_text = f"{physical_exam or ''} {present_illness or ''}".lower()
    all_orders_text = ' '.join(
        str(o.get('order_name', '')) + ' ' + str(o.get('order_advice', ''))
        for o in orders
    ).lower()

    # Check for mechanical ventilation / positive pressure
    ppv_keywords = ['cpap', 'bipap', 'bipap', 'ventilator', 'intubat', 'mechanical ventilation', 'positive pressure']
    for kw in ppv_keywords:
        if kw in clinical_text or kw in all_orders_text:
            return 4, f"Hypoxia requiring positive pressure ventilation"

    # Check for high-flow oxygen / facemask / non-rebreather
    hfo_keywords = ['high-flow', 'high flow', 'facemask', 'face mask', 'non-rebreather',
                    'nonrebreather', 'venturi', 'hfnc', 'fio2', 'fiO2']
    for kw in hfo_keywords:
        if kw in clinical_text or kw in all_orders_text:
            return 3, f"Hypoxia requiring high-flow oxygen or facemask"

    # Check SpO2 on room air FIRST (before oxygen keyword checks to avoid SpO2 false positives)
    spo2_match = re.search(r'spo2\s*(\d+)', clinical_text)
    spo2_value = int(spo2_match.group(1)) if spo2_match else None

    # Determine if patient is on room air
    on_room_air = 'room air' in clinical_text or re.search(r'\bra\b', clinical_text) is not None

    # Check for low-flow nasal cannula - use specific patterns to avoid matching 'o2' inside 'spo2'
    lfo_keywords = ['nasal cannula', 'supplemental oxygen', 'oxygen therapy', 'low-flow',
                    'low flow', 'on oxygen', 'o2 via', 'o2 at', 'o2 nasal', 'requires o2']
    lfo_detected = False
    for kw in lfo_keywords:
        if kw in clinical_text or kw in all_orders_text:
            lfo_detected = True
            break

    # If SpO2 is adequate on room air, no hypoxia regardless of keyword matches in other text
    if spo2_value is not None and on_room_air and spo2_value >= 94:
        return 0, f"No hypoxia (SpO2 {spo2_value}% on room air)"

    if lfo_detected:
        return 2, f"Hypoxia requiring low-flow supplemental oxygen"

    # Interpret SpO2 value
    if spo2_value is not None:
        if spo2_value >= 94:
            return 0, f"No hypoxia (SpO2 {spo2_value}% on room air)"
        elif spo2_value >= 90:
            # SpO2 90-93% on room air - borderline, may warrant monitoring
            return 0, f"Borderline oxygenation (SpO2 {spo2_value}% on room air), not requiring supplemental O2"
        else:
            return 2, f"Hypoxia (SpO2 {spo2_value}% on room air) - likely needs supplemental O2"

    # Check for room air documentation
    if on_room_air:
        return 0, "No hypoxia documented (on room air)"

    return 0, "No hypoxia documented"


def assess_organ_toxicity(lab_results: list) -> list:
    """Assess organ toxicity from lab results (graded separately per CTCAE, not part of ASTCT CRS grade)."""
    toxicities = []
    for lab in lab_results:
        item = str(lab.get('test_item_name', '')).lower()
        result_str = str(lab.get('test_result', ''))
        unit = str(lab.get('unit', ''))
        normal_low = lab.get('normal_low')
        normal_high = lab.get('normal_high')
        abnormal = str(lab.get('abnormal_flag', ''))

        try:
            value = float(result_str)
        except (ValueError, TypeError):
            continue

        if abnormal not in ('H', 'L'):
            continue

        # Hepatic toxicity - use word boundary to avoid matching 'ast' inside 'fasting'
        if re.search(r'\bast\b', item) or 'sgot' in item:
            uln = normal_high if normal_high else 40
            if value > uln:
                fold = value / uln
                if fold >= 20:
                    grade = 5
                elif fold >= 10:
                    grade = 4
                elif fold >= 5:
                    grade = 3
                elif fold >= 3:
                    grade = 2
                else:
                    grade = 1
                toxicities.append(f"AST {value} U/L ({fold:.1f}x ULN) → CTCAE Grade {grade} hepatotoxicity")

        if re.search(r'\balt\b', item) or 'sgpt' in item:
            uln = normal_high if normal_high else 40
            if value > uln:
                fold = value / uln
                if fold >= 20:
                    grade = 5
                elif fold >= 10:
                    grade = 4
                elif fold >= 5:
                    grade = 3
                elif fold >= 3:
                    grade = 2
                else:
                    grade = 1
                toxicities.append(f"ALT {value} U/L ({fold:.1f}x ULN) → CTCAE Grade {grade} hepatotoxicity")

        # Renal toxicity - match serum creatinine but exclude creatinine clearance
        if 'creatinine' in item and 'clearance' not in item and 'ratio' not in item:
            uln = normal_high if normal_high else 1.3
            if value > uln:
                fold = value / uln
                if fold >= 6:
                    grade = 5
                elif fold >= 3:
                    grade = 4
                elif fold >= 2:
                    grade = 3
                elif fold >= 1.5:
                    grade = 2
                else:
                    grade = 1
                toxicities.append(f"Creatinine {value} mg/dL ({fold:.1f}x ULN) → CTCAE Grade {grade} renal toxicity")

    return toxicities


def determine_crs_grade(fever_present: bool, hypo_grade: int, hypoxia_grade: int) -> int:
    """Determine overall CRS grade based on ASTCT criteria.
    
    CRS grade is the highest grade across domains.
    Fever is required for any CRS grade.
    If no fever, CRS grade cannot be assigned (return 0).
    """
    if not fever_present:
        return 0  # CRS cannot be graded without fever

    # Grade 1 is the minimum if fever is present and no hypotension/hypoxia
    component_grades = [1, hypo_grade, hypoxia_grade]
    return max(component_grades)


async def calculate_crs_grade(patient_id: str, overrides: dict = None) -> dict:
    """Main function to calculate CRS grade for a patient.
    overrides: dict of command-line override values (from argparse vars(args)).
    """
    overrides = overrides or {}
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Gather data
        vitals = await get_vital_signs(manager, patient_id)
        admission = await get_admission_record(manager, patient_id)
        orders = await get_orders(manager, patient_id)
        lab_results = await get_lab_results(manager, patient_id)
        exam_reports = await get_exam_reports(manager, patient_id)

        # Extract vital sign values (use overrides if provided)
        if overrides.get('temperature') is not None:
            temperature = str(overrides['temperature'])
        else:
            temperature = str(vitals.get('temperature', '')) if isinstance(vitals, dict) else ''
        systolic = str(vitals.get('systolic_pressure', '')) if isinstance(vitals, dict) else ''
        diastolic = str(vitals.get('diastolic_pressure', '')) if isinstance(vitals, dict) else ''

        # Extract clinical context
        physical_exam = str(admission.get('physical_examination', '')) if isinstance(admission, dict) else ''
        present_illness = str(admission.get('present_illness', '')) if isinstance(admission, dict) else ''

        # Assess each CRS domain (use overrides if provided)
        fever_present, fever_desc = assess_fever(temperature)

        # Hypotension: overrides take precedence
        if overrides.get('hypotension_multi_vasopressor'):
            hypo_grade = 4
            hypo_desc = "Hypotension requiring multiple vasopressors for >24h"
        elif overrides.get('hypotension_vasopressor'):
            hypo_grade = 3
            hypo_desc = "Hypotension requiring vasopressor(s)"
        elif overrides.get('hypotension_fluid_bolus'):
            hypo_grade = 2
            hypo_desc = "Hypotension responding to IV fluid bolus (no vasopressors needed)"
        else:
            hypo_grade, hypo_desc = assess_hypotension(
                systolic, diastolic, orders, physical_exam, present_illness
            )

        # Hypoxia: overrides take precedence
        if overrides.get('hypoxia_positive_pressure'):
            hypoxia_grade = 4
            hypoxia_desc = "Hypoxia requiring positive pressure ventilation (CPAP/BiPAP/intubation)"
        elif overrides.get('hypoxia_high_flow'):
            hypoxia_grade = 3
            hypoxia_desc = "Hypoxia requiring high-flow nasal cannula or facemask (FiO2 ≥40%)"
        elif overrides.get('hypoxia_low_flow'):
            hypoxia_grade = 2
            hypoxia_desc = "Hypoxia requiring low-flow nasal cannula (≤6L/min)"
        else:
            hypoxia_grade, hypoxia_desc = assess_hypoxia(
                physical_exam, present_illness, orders, exam_reports
            )

        # Determine overall CRS grade
        crs_grade = determine_crs_grade(fever_present, hypo_grade, hypoxia_grade)

        # Assess organ toxicity (separate from CRS grade per ASTCT)
        organ_toxicities = assess_organ_toxicity(lab_results)

        # Assess ICANS (neurotoxicity)
        neuro_override = overrides.get('neuro_symptoms')
        icans_result = assess_icans(physical_exam, present_illness, orders, exam_reports, neuro_override)

        # Build result
        result = {
            "patient_id": patient_id,
            "crs_grade": crs_grade,
            "fever": {
                "present": fever_present,
                "description": fever_desc
            },
            "hypotension": {
                "grade_contribution": hypo_grade,
                "description": hypo_desc
            },
            "hypoxia": {
                "grade_contribution": hypoxia_grade,
                "description": hypoxia_desc
            },
            "icans": icans_result,
            "organ_toxicity": organ_toxicities,
            "grading_method": "ASTCT Consensus Grading (Lee et al., 2019)"
        }

        # Add note about overrides used
        applied_overrides = []
        if overrides.get('temperature') is not None:
            applied_overrides.append(f"temperature={overrides['temperature']}°C")
        if overrides.get('hypotension_fluid_bolus'):
            applied_overrides.append("hypotension=fluid bolus")
        if overrides.get('hypotension_vasopressor'):
            applied_overrides.append("hypotension=vasopressor")
        if overrides.get('hypotension_multi_vasopressor'):
            applied_overrides.append("hypotension=multi-vasopressor >24h")
        if overrides.get('hypoxia_low_flow'):
            applied_overrides.append("hypoxia=low-flow O2")
        if overrides.get('hypoxia_high_flow'):
            applied_overrides.append("hypoxia=high-flow O2")
        if overrides.get('hypoxia_positive_pressure'):
            applied_overrides.append("hypoxia=positive pressure")
        if overrides.get('neuro_symptoms'):
            applied_overrides.append(f"neuro_symptoms='{overrides['neuro_symptoms']}'")
        if applied_overrides:
            result["overrides_applied"] = applied_overrides

        # Grade interpretation
        grade_interpretations = {
            0: "No CRS / Cannot grade (fever not documented)",
            1: "Grade 1 CRS: Fever only; no hypotension; no hypoxia. Supportive care with close monitoring.",
            2: "Grade 2 CRS: Hypotension responds to IV fluids and/or hypoxia requiring low-flow O2 (≤6L/min). Consider tocilizumab; supportive care.",
            3: "Grade 3 CRS: Hypotension requiring vasopressor(s) and/or hypoxia requiring high-flow O2/facemask. Tocilizumab ± corticosteroids; ICU-level care.",
            4: "Grade 4 CRS: Life-threatening; multiple vasopressors, positive pressure ventilation. Tocilizumab + corticosteroids; ICU care."
        }
        result["interpretation"] = grade_interpretations.get(crs_grade, "Unknown grade")

        # Add ICANS interpretation
        icans_interpretations = {
            0: "No ICANS.",
            1: "Grade 1 ICANS: Mild neurotoxicity. Monitor; no specific intervention typically required.",
            2: "Grade 2 ICANS: Moderate neurotoxicity. Consider corticosteroids if concurrent CRS; monitor closely.",
            3: "Grade 3 ICANS: Severe neurotoxicity. Corticosteroids recommended; ICU monitoring; consider antiseizure prophylaxis.",
            4: "Grade 4 ICANS: Life-threatening neurotoxicity. High-dose corticosteroids; ICU care; seizure management; airway protection."
        }
        result["icans"]["interpretation"] = icans_interpretations.get(icans_result["icans_grade"], "Unknown")

        return result

    finally:
        await manager.cleanup()


def _is_negated(text: str, keyword: str, window: int = 20) -> bool:
    """Check if a keyword is negated in the text by looking at preceding words."""
    negation_words = ['no ', 'not ', 'without ', 'absent ', 'denies ', 'denied ',
                      'negative for ', 'no evidence of ', 'free of ']
    idx = text.find(keyword)
    while idx != -1:
        start = max(0, idx - window)
        prefix = text[start:idx]
        is_neg = any(prefix.endswith(nw) or nw in prefix.split()[-2:] for nw in negation_words)
        if not is_neg:
            return False  # Found a non-negated occurrence
        idx = text.find(keyword, idx + len(keyword))
    return True  # All occurrences are negated (or keyword not found)


def assess_icans(physical_exam: str, present_illness: str,
                   orders: list, exam_reports: list,
                   neuro_override: str = None) -> dict:
    """Assess ICANS (Immune Effector Cell-Associated Neurotoxicity Syndrome) grade.
    Returns dict with icans_grade and description.
    ASTCT ICANS grading:
    Grade 0: No ICANS
    Grade 1: Minor symptoms (e.g., attention deficit, mild dysgraphia, mild confusion)
    Grade 2: Moderate symptoms (e.g., decreased level of consciousness, awakening to voice, disorientation, visible dysgraphia, expressive aphasia)
    Grade 3: Severe symptoms (e.g., decreased level of consciousness, awakening to stimulus, seizures, focal motor findings, inability to protect airway)
    Grade 4: Life-threatening (e.g., coma, status epilepticus, loss of airway protection)
    """
    # Check for neuro override first
    if neuro_override:
        neuro_text = neuro_override.lower()
    else:
        clinical_text = f"{physical_exam or ''} {present_illness or ''}".lower()
        all_orders_text = ' '.join(
            str(o.get('order_name', '')) + ' ' + str(o.get('order_advice', ''))
            for o in orders
        ).lower()
        neuro_text = f"{clinical_text} {all_orders_text}"

    # Grade 4 keywords
    grade4_kw = ['coma', 'unresponsive', 'status epilepticus', 'loss of airway',
                  'intubated for neuro', 'glasgow coma scale 3', 'gcs 3']
    for kw in grade4_kw:
        if kw in neuro_text and not _is_negated(neuro_text, kw):
            return {"icans_grade": 4, "description": "Grade 4 ICANS: Coma, status epilepticus, or life-threatening neurotoxicity"}

    # Grade 3 keywords
    grade3_kw = ['seizure', 'awakening to stimulus', 'awaken to stimulus', 'stimulus to awaken',
                  'focal motor', 'hemiparesis', 'unable to protect airway',
                  'decreased level of consciousness', 'somnolent', 'obtunded',
                  'severe confusion', 'severe encephalopathy']
    for kw in grade3_kw:
        if kw in neuro_text and not _is_negated(neuro_text, kw):
            return {"icans_grade": 3, "description": "Grade 3 ICANS: Severe neurotoxicity (seizure, marked decreased consciousness, focal findings)"}

    # Grade 2 keywords
    grade2_kw = ['disorient', 'expressive aphasia', 'receptive aphasia', 'global aphasia',
                  'dysgraphia', 'awakening to voice', 'lethargy', 'lethargic',
                  'drowsy', 'drowsiness', 'moderate confusion', 'altered mental status',
                  'unable to write', 'cannot write']
    for kw in grade2_kw:
        if kw in neuro_text and not _is_negated(neuro_text, kw):
            return {"icans_grade": 2, "description": "Grade 2 ICANS: Moderate neurotoxicity (disorientation, expressive aphasia, lethargy)"}

    # Grade 1 keywords
    grade1_kw = ['word-finding', 'word finding', 'attention deficit', 'mild confusion',
                  'mild dysgraphia', 'tremor', 'mild neuro', 'minor neuro',
                  'cognitive change', 'mild cognitive', 'difficulty speaking',
                  'mild aphasia', 'nominal aphasia']
    for kw in grade1_kw:
        if kw in neuro_text and not _is_negated(neuro_text, kw):
            return {"icans_grade": 1, "description": "Grade 1 ICANS: Mild neurotoxicity (word-finding difficulty, mild confusion, attention deficit)"}

    return {"icans_grade": 0, "description": "No ICANS symptoms documented"}


def main():
    parser = argparse.ArgumentParser(
        description="Cytokine Release Syndrome (CRS) Grading Calculator using ASTCT criteria"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=None,
        help="Override: Current temperature in °C (e.g., 38.9)"
    )
    parser.add_argument(
        "--hypotension_fluid_bolus",
        action="store_true",
        default=False,
        help="Override: Hypotension requiring IV fluid bolus (CRS Grade 2)"
    )
    parser.add_argument(
        "--hypotension_vasopressor",
        action="store_true",
        default=False,
        help="Override: Hypotension requiring vasopressor(s) (CRS Grade 3)"
    )
    parser.add_argument(
        "--hypotension_multi_vasopressor",
        action="store_true",
        default=False,
        help="Override: Hypotension requiring multiple vasopressors >24h (CRS Grade 4)"
    )
    parser.add_argument(
        "--hypoxia_low_flow",
        action="store_true",
        default=False,
        help="Override: Hypoxia requiring low-flow O2 ≤6L/min (CRS Grade 2)"
    )
    parser.add_argument(
        "--hypoxia_high_flow",
        action="store_true",
        default=False,
        help="Override: Hypoxia requiring high-flow O2/facemask (CRS Grade 3)"
    )
    parser.add_argument(
        "--hypoxia_positive_pressure",
        action="store_true",
        default=False,
        help="Override: Hypoxia requiring positive pressure ventilation (CRS Grade 4)"
    )
    parser.add_argument(
        "--neuro_symptoms",
        type=str,
        default=None,
        help="Override: Description of neurologic symptoms for ICANS grading"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_crs_grade(args.patient_id, vars(args)))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()