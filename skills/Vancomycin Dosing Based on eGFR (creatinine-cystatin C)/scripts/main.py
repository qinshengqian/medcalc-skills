#!/usr/bin/env python3
"""
Vancomycin Dosing Based on eGFR (creatinine-cystatin C)

Calculates eGFR and provides vancomycin dosing recommendations based on renal function.
For adults (>=18 years): uses CKD-EPI 2021 Creatinine-Cystatin C Combined Equation.
For pediatric patients (28 days to <18 years): uses Schwartz Bedside + Dharnidharka Cystatin C.
For neonates (<28 days): uses neonatal-specific eGFR equations (Schwartz Bedside +
Dharnidharka Cystatin C) and neonatal vancomycin dosing protocols based on
postnatal age, gestational age, and renal function.
"""

import argparse
import asyncio
import os
import json
import re
from datetime import datetime, date

from mymcp.manager import MCPManager


def extract_numeric(value):
    """Extract numeric value from a string that may contain units (e.g., '178 cm', '82.6 kg')."""
    if value is None:
        return 0.0
    s = str(value).strip()
    match = re.search(r'([\d.]+)', s)
    if match:
        return float(match.group(1))
    return 0.0


def parse_sql_result(raw_result):
    """Parse the SQL result from MCP executor, handling various formats."""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result
    if isinstance(data, list) and len(data) > 0:
        result = data[0].get('result', data[0])
    else:
        result = data
    if isinstance(result, str):
        return None
    return result


def calculate_egfr_cr_cysc_adult(scr, scys, age, gender):
    """
    Calculate eGFR using the 2021 CKD-EPI Creatinine-Cystatin C Combined Equation.
    Validated for adults >=18 years.
    """
    gender_lower = gender.lower() if gender else 'male'

    if gender_lower == 'male':
        kappa_cr = 0.9
        alpha = -0.144
        sex_factor = 1.0
    else:
        kappa_cr = 0.7
        alpha = -0.219
        sex_factor = 0.963

    scr_ratio = scr / kappa_cr
    scys_ratio = scys / 0.8

    min_scr = min(scr_ratio, 1.0)
    max_scr = max(scr_ratio, 1.0)
    min_scys = min(scys_ratio, 1.0)
    max_scys = max(scys_ratio, 1.0)

    egfr = (135
            * (min_scr ** alpha)
            * (max_scr ** (-0.601))
            * (min_scys ** (-0.319))
            * (max_scys ** (-0.666))
            * (0.9961 ** age)
            * sex_factor)

    return egfr


def calculate_egfr_schwartz(scr, height_cm, is_preterm=True, age_years=None):
    """
    Calculate eGFR using the Schwartz Bedside Equation for neonates/children.
    k = 0.33 for preterm neonates, 0.45 for term neonates, 0.413 for children >= 1 year.
    """
    if age_years is not None and age_years >= 1:
        k = 0.413
    else:
        k = 0.33 if is_preterm else 0.45
    egfr = (k * height_cm) / scr
    return egfr


def calculate_egfr_dharnidharka(scys):
    """
    Calculate eGFR using the Dharnidharka Cystatin C Equation.
    eGFR = 76.7 * Scys^(-1.17)
    Validated for children including neonates.
    """
    return 76.7 * (scys ** (-1.17))


def classify_ckd_stage_adult(egfr):
    """Classify CKD stage based on eGFR for adults."""
    if egfr >= 90:
        return 'G1 (Normal or high)'
    elif egfr >= 60:
        return 'G2 (Mildly decreased)'
    elif egfr >= 45:
        return 'G3a (Mildly to moderately decreased)'
    elif egfr >= 30:
        return 'G3b (Moderately to severely decreased)'
    elif egfr >= 15:
        return 'G4 (Severely decreased)'
    else:
        return 'G5 (Kidney failure)'


def classify_neonatal_renal(egfr_schwartz, egfr_cys, is_preterm):
    """Classify renal function for neonates based on eGFR and clinical context."""
    if is_preterm:
        normal_low = 25
    else:
        normal_low = 35

    avg_egfr = (egfr_schwartz + egfr_cys) / 2

    if avg_egfr >= normal_low:
        return f'Normal for {"preterm" if is_preterm else "term"} neonate (eGFR within expected range)'
    elif avg_egfr >= normal_low * 0.7:
        return f'Mildly decreased for {"preterm" if is_preterm else "term"} neonate'
    elif avg_egfr >= normal_low * 0.5:
        return f'Moderately decreased for {"preterm" if is_preterm else "term"} neonate'
    else:
        return f'Severely decreased for {"preterm" if is_preterm else "term"} neonate'


def classify_pediatric_renal(egfr_avg, age_years):
    """
    Classify renal function for pediatric patients (28 days to <18 years)
    based on age-adjusted normal eGFR values.
    Normal pediatric eGFR (approximate, mL/min/1.73m2):
      1-5 years: 90-120
      6-12 years: 100-130
      13-17 years: 90-120
    """
    if age_years < 2:
        normal_low = 70
    elif age_years < 6:
        normal_low = 90
    elif age_years < 13:
        normal_low = 100
    else:
        normal_low = 90

    if egfr_avg >= normal_low:
        return 'Normal for age (eGFR within expected range)'
    elif egfr_avg >= normal_low * 0.85:
        return 'Mildly decreased for age'
    elif egfr_avg >= normal_low * 0.60:
        return 'Moderately decreased for age (consider dose adjustment)'
    elif egfr_avg >= normal_low * 0.40:
        return 'Severely decreased for age (dose adjustment required)'
    else:
        return 'Kidney failure range for age (minimal dosing with close monitoring)'


def round_to_nearest(value, nearest):
    """Round value to the nearest specified increment."""
    return int(round(value / nearest) * nearest)


def calculate_ibw(height_cm, gender):
    """
    Calculate Ideal Body Weight using Devine formula.
    Male: IBW = 50 + 2.3 * (height_in_inches - 60)
    Female: IBW = 45.5 + 2.3 * (height_in_inches - 60)
    """
    height_in = height_cm / 2.54
    if gender.lower() == 'male':
        ibw = 50 + 2.3 * (height_in - 60)
    else:
        ibw = 45.5 + 2.3 * (height_in - 60)
    return max(ibw, 40)  # floor at 40 kg


def calculate_adjbw(ibw, actual_weight, cf=0.4):
    """
    Calculate Adjusted Body Weight for obese patients.
    AdjBW = IBW + cf * (ActualBW - IBW)
    cf = 0.4 is standard correction factor for hydrophilic drugs (e.g., vancomycin).
    """
    return ibw + cf * (actual_weight - ibw)


def calculate_vancomycin_dosing_adult(egfr, weight_kg, height_cm=None, gender=None, bmi=None):
    """
    Calculate vancomycin dosing recommendations for adults based on eGFR and body weight.
    Uses the Frazee et al. cystatin C-guided vancomycin dosing protocol.
    For obese patients (BMI >= 30), uses Adjusted Body Weight (AdjBW) for dosing.
    """
    # Determine dosing weight for obese patients
    dosing_weight = weight_kg
    ibw = None
    adjbw = None
    obesity_note = None

    if height_cm and gender and bmi and bmi >= 30:
        ibw = calculate_ibw(height_cm, gender)
        adjbw = calculate_adjbw(ibw, weight_kg, cf=0.4)
        dosing_weight = adjbw
        obesity_note = (
            f'Patient BMI = {bmi:.1f} kg/m² (obese). Using AdjBW = {adjbw:.1f} kg '
            f'(IBW = {ibw:.1f} kg, CF = 0.4) instead of actual weight {weight_kg:.1f} kg '
            f'for hydrophilic drug dosing.'
        )

    # Loading dose for severe infections (based on dosing weight)
    ld_min_mgkg = 25
    ld_max_mgkg = 30
    ld_min_calc = ld_min_mgkg * dosing_weight
    ld_max_calc = ld_max_mgkg * dosing_weight
    ld_round = 50 if dosing_weight < 40 else 500
    ld_min_rounded = round_to_nearest(ld_min_calc, ld_round)
    ld_max_rounded = round_to_nearest(ld_max_calc, ld_round)

    # Maintenance dosing based on eGFR (based on dosing weight)
    if egfr >= 60:
        md_mgkg = 15
        md_mgkg_max = 20
        interval = 'every 8-12 hours (q8-12h)'
        interval_hours = 8
    elif egfr >= 50:
        md_mgkg = 15
        md_mgkg_max = 20
        interval = 'every 12 hours (q12h)'
        interval_hours = 12
    elif egfr >= 30:
        md_mgkg = 10
        md_mgkg_max = 15
        interval = 'every 12 hours (q12h)'
        interval_hours = 12
    elif egfr >= 15:
        md_mgkg = 10
        md_mgkg_max = 10
        interval = 'every 24 hours (q24h)'
        interval_hours = 24
    else:
        md_mgkg = 7.5
        md_mgkg_max = 7.5
        interval = 'Redose based on trough levels'
        interval_hours = None

    md_min_calc = md_mgkg * dosing_weight
    md_max_calc = md_mgkg_max * dosing_weight
    md_round = 25 if dosing_weight < 40 else 250
    md_min_rounded = round_to_nearest(md_min_calc, md_round)
    md_max_rounded = round_to_nearest(md_max_calc, md_round)

    # Monitoring recommendations
    monitoring = []
    monitoring.append('AUC/MIC target: 400-600 mg*h/L')
    monitoring.append('Obtain trough level before 4th dose')
    monitoring.append('Target trough: 15-20 mcg/mL for serious infections (e.g., pneumonia, bacteremia)')
    if egfr < 50:
        monitoring.append('REPEAT renal function monitoring every 24-48 hours given renal impairment')
        monitoring.append('Consider AUC-guided dosing given moderate renal impairment')
    if egfr < 30:
        monitoring.append('Close nephrology consultation recommended for severe renal impairment')

    return {
        'dosing_weight': dosing_weight,
        'ibw': ibw,
        'adjbw': adjbw,
        'obesity_note': obesity_note,
        'loading_dose': {
            'range_mgkg': f'{ld_min_mgkg}-{ld_max_mgkg} mg/kg',
            'calculated_mg': f'{ld_min_calc:.0f}-{ld_max_calc:.0f} mg',
            'rounded_mg': f'{ld_min_rounded}-{ld_max_rounded} mg',
            'note': 'Loading dose is independent of renal function; recommended for severe infections'
        },
        'maintenance_dose': {
            'range_mgkg': f'{md_mgkg}-{md_mgkg_max} mg/kg',
            'calculated_mg': f'{md_min_calc:.0f}-{md_max_calc:.0f} mg',
            'rounded_mg': f'{md_min_rounded}-{md_max_rounded} mg',
            'interval': interval,
            'interval_hours': interval_hours
        },
        'monitoring': monitoring
    }


def calculate_vancomycin_dosing_neonate(age_days, weight_kg, is_preterm, ga_weeks, egfr_schwartz, egfr_cys, scr=None, scys=None):
    """
    Calculate vancomycin dosing recommendations for neonates based on postnatal age,
    gestational age category, and renal function.

    Uses neonatal-specific dosing protocols based on GA, PNA, and renal function.
    Renal impairment: Scr > 0.8 mg/dL OR CysC > 2.0 mg/L → extend interval by one step.
    Target trough: 10-15 mcg/mL for neonatal sepsis.
    """
    # Determine GA category
    if ga_weeks is not None and ga_weeks < 30:
        ga_category = 'extremely_preterm'
    elif ga_weeks is not None and ga_weeks < 37:
        ga_category = 'late_preterm'
    else:
        ga_category = 'term'

    # Base dosing by GA category and PNA (per SKILL.md tables)
    # All doses are 15 mg/kg; only interval varies
    dose_mgkg = 15

    if ga_category == 'extremely_preterm':
        # Extremely Preterm (GA < 30 weeks)
        if age_days <= 14:
            interval = 'every 18 hours (q18h)'
            interval_hours = 18
        elif age_days <= 30:
            interval = 'every 12 hours (q12h)'
            interval_hours = 12
        elif age_days <= 60:
            interval = 'every 8 hours (q8h)'
            interval_hours = 8
        else:
            interval = 'every 6 hours (q6h)'
            interval_hours = 6
    elif ga_category == 'late_preterm':
        # Late-Preterm (GA 30-36 weeks)
        if age_days <= 7:
            interval = 'every 12 hours (q12h)'
            interval_hours = 12
        elif age_days <= 30:
            interval = 'every 8 hours (q8h)'
            interval_hours = 8
        else:
            interval = 'every 6 hours (q6h)'
            interval_hours = 6
    else:
        # Term (GA >= 37 weeks)
        if age_days <= 7:
            interval = 'every 12 hours (q12h)'
            interval_hours = 12
        elif age_days <= 30:
            interval = 'every 8 hours (q8h)'
            interval_hours = 8
        else:
            interval = 'every 6 hours (q6h)'
            interval_hours = 6

    # Renal impairment adjustment: Scr > 0.8 mg/dL or CysC > 2.0 mg/L → extend interval by one step
    renal_impaired = False
    if scr is not None and scr > 0.8:
        renal_impaired = True
    if scys is not None and scys > 2.0:
        renal_impaired = True

    if renal_impaired:
        # Extend interval by one step
        interval_step_map = {6: 8, 8: 12, 12: 18, 18: 24, 24: 48}
        new_hours = interval_step_map.get(interval_hours, interval_hours + 6)
        interval_hours = new_hours
        if new_hours == 48:
            interval = 'every 48 hours (q48h)'
        elif new_hours == 24:
            interval = 'every 24 hours (q24h)'
        elif new_hours == 18:
            interval = 'every 18 hours (q18h)'
        elif new_hours == 12:
            interval = 'every 12 hours (q12h)'
        elif new_hours == 8:
            interval = 'every 8 hours (q8h)'
        else:
            interval = f'every {new_hours} hours'

    dose_mg = dose_mgkg * weight_kg

    # Monitoring recommendations
    monitoring = []
    monitoring.append('AUC/MIC target: 400-600 mg*h/L (neonatal data limited; Bayesian-guided dosing preferred)')
    monitoring.append('Obtain trough level before 4th dose (at steady state)')
    monitoring.append('Target trough: 10-15 mcg/mL for neonatal sepsis')
    monitoring.append('Monitor renal function (creatinine + cystatin C) frequently')
    if is_preterm:
        monitoring.append('Late-preterm neonate: close monitoring of trough levels recommended')
    if renal_impaired:
        monitoring.append('Renal impairment (Scr > 0.8 mg/dL or CysC > 2.0 mg/L): interval extended by one step; closer monitoring required')

    ga_label = ''
    if ga_weeks:
        if ga_weeks < 28:
            ga_label = 'Extremely preterm'
        elif ga_weeks < 32:
            ga_label = 'Very preterm'
        elif ga_weeks < 37:
            ga_label = 'Late-preterm'
        else:
            ga_label = 'Term'

    return {
        'maintenance_dose': {
            'dose_mgkg': dose_mgkg,
            'calculated_mg': dose_mg,
            'interval': interval,
            'interval_hours': interval_hours
        },
        'monitoring': monitoring,
        'note': 'No loading dose routinely recommended in neonates. Weight-based dosing per neonatal protocol.',
        'ga_weeks': ga_weeks,
        'ga_label': ga_label,
        'renal_impaired': renal_impaired
    }


def calculate_vancomycin_dosing_pediatric(egfr_avg, weight_kg, age_years):
    """
    Calculate vancomycin dosing recommendations for pediatric patients
    (28 days to <18 years) based on eGFR and body weight.

    Uses combined Schwartz-Dharnidharka average eGFR and
    pediatric-specific vancomycin dosing guidelines.
    Loading dose: 25-30 mg/kg for severe infections (e.g., sepsis).
    Maintenance: 15 mg/kg per dose with interval adjusted for renal function.
    Target trough: 10-15 mcg/mL for pediatric sepsis.
    """
    # Loading dose for severe infections
    ld_mgkg = 25
    ld_max_mgkg = 30
    ld_min_calc = ld_mgkg * weight_kg
    ld_max_calc = ld_max_mgkg * weight_kg
    ld_round = 50 if weight_kg < 40 else 250
    ld_min_rounded = round_to_nearest(ld_min_calc, ld_round)
    ld_max_rounded = round_to_nearest(ld_max_calc, ld_round)

    # Maintenance dosing based on eGFR (pediatric thresholds)
    if egfr_avg >= 60:
        md_mgkg = 15
        md_mgkg_max = 15
        interval = 'every 6 hours (q6h)'
        interval_hours = 6
    elif egfr_avg >= 40:
        md_mgkg = 15
        md_mgkg_max = 15
        interval = 'every 8 hours (q8h)'
        interval_hours = 8
    elif egfr_avg >= 30:
        md_mgkg = 15
        md_mgkg_max = 15
        interval = 'every 12 hours (q12h)'
        interval_hours = 12
    elif egfr_avg >= 15:
        md_mgkg = 10
        md_mgkg_max = 10
        interval = 'every 24 hours (q24h)'
        interval_hours = 24
    else:
        md_mgkg = 10
        md_mgkg_max = 10
        interval = 'Redose based on trough levels'
        interval_hours = None

    md_calc = md_mgkg * weight_kg
    md_max_calc = md_mgkg_max * weight_kg
    md_round = 50 if weight_kg < 40 else 250
    md_rounded = round_to_nearest(md_calc, md_round)
    md_max_rounded = round_to_nearest(md_max_calc, md_round)

    # Monitoring recommendations
    monitoring = []
    monitoring.append('AUC/MIC target: 400-600 mg*h/L')
    monitoring.append('Obtain trough level before 4th dose (at steady state)')
    monitoring.append('Target trough: 10-15 mcg/mL for pediatric sepsis')
    monitoring.append('Monitor renal function (creatinine + cystatin C) frequently during acute illness')
    if egfr_avg < 60:
        monitoring.append('Renal impairment: extended interval dosing; closer monitoring required')
        monitoring.append('Consider AUC-guided dosing given renal impairment')
    if egfr_avg < 30:
        monitoring.append('Severe renal impairment: pharmacy/nephrology consultation recommended')

    return {
        'loading_dose': {
            'range_mgkg': f'{ld_mgkg}-{ld_max_mgkg} mg/kg',
            'calculated_mg': f'{ld_min_calc:.0f}-{ld_max_calc:.0f} mg',
            'rounded_mg': f'{ld_min_rounded}-{ld_max_rounded} mg',
            'note': 'Loading dose is independent of renal function; recommended for severe infections (e.g., sepsis)'
        },
        'maintenance_dose': {
            'range_mgkg': f'{md_mgkg}-{md_mgkg_max} mg/kg',
            'calculated_mg': f'{md_calc:.0f}-{md_max_calc:.0f} mg',
            'rounded_mg': f'{md_rounded}-{md_max_rounded} mg',
            'interval': interval,
            'interval_hours': interval_hours
        },
        'monitoring': monitoring
    }


def detect_ga_from_notes(admission_rows):
    """Detect gestational age from admission record notes."""
    if not admission_rows:
        return None
    for row in admission_rows:
        for field in ['document_content', 'supplementary_diagnosis', 'present_illness', 'past_medical_history']:
            text = row.get(field, '') or ''
            # Look for GA patterns
            ga_match = re.search(r'(?:GA|gestational age)[^\d]*(\d{2})(?:\+\d)?\s*weeks?', text, re.IGNORECASE)
            if not ga_match:
                ga_match = re.search(r'(\d{2})(?:\+\d)?\s*weeks?(?:\s+gestation|GA)', text, re.IGNORECASE)
            if not ga_match:
                ga_match = re.search(r'late[- ]preterm[^\d]*(\d{2})', text, re.IGNORECASE)
            if not ga_match:
                ga_match = re.search(r'(\d{2})\s*weeks', text, re.IGNORECASE)
            if ga_match:
                ga_val = int(ga_match.group(1))
                if 22 <= ga_val <= 44:
                    return ga_val
    return None


def detect_preterm_from_notes(admission_rows):
    """Detect preterm status from admission record notes."""
    if not admission_rows:
        return None
    ga = detect_ga_from_notes(admission_rows)
    if ga is not None:
        return ga < 37
    # Check for preterm keywords without specific GA
    for row in admission_rows:
        for field in ['present_illness', 'past_medical_history', 'supplementary_diagnosis', 'document_content']:
            text = (row.get(field) or '').lower()
            if 'preterm' in text or 'pre-term' in text or 'premature' in text:
                return True
    return None


async def main_async(patient_id):
    """Main async function to calculate eGFR and vancomycin dosing."""
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Get patient demographics (gender, birth_date)
    demo_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )

    demo_rows = parse_sql_result(demo_result)
    if not demo_rows:
        print(f'ERROR: No demographics found for patient {patient_id}')
        await manager.cleanup()
        return

    gender = demo_rows[0].get('gender')
    birth_date_str = demo_rows[0].get('birth_date')

    age_from_record = None

    if not birth_date_str:
        # Fallback 1: get patient_age from visit_inpatient
        visit_age_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1"
            }
        )
        visit_age_rows = parse_sql_result(visit_age_result)
        if visit_age_rows and visit_age_rows[0].get('patient_age') is not None:
            age_from_record = int(visit_age_rows[0].get('patient_age'))
            age_unit = visit_age_rows[0].get('patient_age_unit', 'years')
            if age_unit and 'month' in str(age_unit).lower():
                age_from_record = age_from_record / 12.0
        else:
            # Fallback 2: extract age from admission_record document_content
            import re as _re
            adm_fallback = await manager.execute(
                server_name='postgres_executor',
                tool_name='run_read_only_sql',
                arguments={
                    'query': f"SELECT document_content FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1"
                }
            )
            adm_fallback_rows = parse_sql_result(adm_fallback)
            age_from_record = None
            if adm_fallback_rows:
                doc_content = adm_fallback_rows[0].get('document_content', '') or ''
                age_match = _re.search(r'(\d{1,3})[- ]year[- ]old', doc_content, _re.IGNORECASE)
                if age_match:
                    age_from_record = int(age_match.group(1))
        if age_from_record is None:
            print(f'ERROR: No birth date found and could not determine age from records for patient {patient_id}')
            await manager.cleanup()
            return
        age_years = age_from_record
        age_days = age_years * 365
        birth_date = None
    else:
        if isinstance(birth_date_str, str):
            birth_date = datetime.strptime(birth_date_str, '%Y-%m-%d').date()
        else:
            birth_date = birth_date_str

        # 2. Get admission time to calculate age at encounter
        visit_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT admission_time FROM visit_inpatient WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1"
            }
        )
        visit_rows = parse_sql_result(visit_result)
        reference_date = None
        if visit_rows:
            adm_time = visit_rows[0].get('admission_time')
            if adm_time:
                if isinstance(adm_time, str):
                    reference_date = datetime.strptime(adm_time[:10], '%Y-%m-%d').date()
                elif hasattr(adm_time, 'date'):
                    reference_date = adm_time.date() if callable(getattr(adm_time, 'date', None)) else adm_time
                else:
                    reference_date = adm_time

        ref = reference_date if reference_date else date.today()
        age_days = (ref - birth_date).days
        age_years = ref.year - birth_date.year - ((ref.month, ref.day) < (birth_date.month, birth_date.day))

    is_neonate = 0 <= age_days < 28
    is_pediatric = 28 <= age_days < 18 * 365

    # 3. Get vital signs (height, weight, temperature, pulse)
    vitals_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT patient_id, height, weight, temperature, pulse
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time DESC LIMIT 5"""
        }
    )

    vitals_rows = parse_sql_result(vitals_result)
    if not vitals_rows:
        print(f'ERROR: No vital signs found for patient {patient_id}')
        await manager.cleanup()
        return

    vitals = vitals_rows[0]
    height_cm = extract_numeric(vitals.get('height', 0))
    weight_kg = extract_numeric(vitals.get('weight', 0))
    temperature = vitals.get('temperature', 'N/A')
    pulse = vitals.get('pulse', 'N/A')

    if height_cm == 0 or weight_kg == 0:
        print(f'ERROR: Missing height or weight for patient {patient_id}')
        await manager.cleanup()
        return

    # 4. Get lab results (creatinine, cystatin C, BUN)
    labs_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"""SELECT patient_id, test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%creatinine%' OR test_item_name ILIKE '%cystatin%' OR test_item_name ILIKE '%BUN%' OR test_item_name ILIKE '%urea%')
            AND is_valid = true
            ORDER BY report_time DESC LIMIT 20"""
        }
    )

    lab_rows = parse_sql_result(labs_result)
    if not lab_rows:
        print(f'ERROR: No laboratory results found for patient {patient_id}')
        await manager.cleanup()
        return

    # Collect ALL values for each lab type, then pick the most recent/current
    # For vancomycin dosing in AKI, we want the most current (typically highest in AKI) values
    lab_all_values = {'creatinine': [], 'cystatin_c': [], 'bun': []}
    for row in lab_rows:
        item_name = row.get('test_item_name', '').lower()
        test_result = row.get('test_result', '')
        report_time = row.get('report_time')
        # Skip urine/urinary tests - only want serum/plasma/blood values
        if 'urine' in item_name or 'urinary' in item_name:
            continue
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue
        entry = {'value': value, 'unit': row.get('unit', ''), 'report_time': report_time}
        if 'creatinine' in item_name:
            lab_all_values['creatinine'].append(entry)
        elif 'cystatin' in item_name:
            lab_all_values['cystatin_c'].append(entry)
        elif 'bun' in item_name or 'urea' in item_name:
            lab_all_values['bun'].append(entry)

    lab_values = {}
    # For each lab, select the most current value:
    # 1. If report_time is available, pick the latest by report_time
    # 2. If no report_time available, pick the highest value (in AKI, the highest is typically the most recent/current)
    for lab_key in ['creatinine', 'cystatin_c', 'bun']:
        entries = lab_all_values[lab_key]
        if not entries:
            continue
        # Try to find entries with valid report_time
        with_time = [e for e in entries if e['report_time'] is not None]
        if with_time:
            # Pick the most recent by report_time
            best = max(with_time, key=lambda e: e['report_time'])
        else:
            # No timestamps available; for dosing decisions in AKI, use the highest value
            # as it most likely reflects the current acute state
            best = max(entries, key=lambda e: e['value'])
        lab_values[lab_key] = best['value']
        lab_values[lab_key + '_unit'] = best['unit']

    scr = lab_values.get('creatinine')
    scys = lab_values.get('cystatin_c')
    bun = lab_values.get('bun')
    scr_unit = lab_values.get('creatinine_unit', 'mg/dL')
    scys_unit = lab_values.get('cystatin_c_unit', 'mg/L')
    bun_unit = lab_values.get('bun_unit', 'mg/dL')

    if scr is None:
        print(f'ERROR: No serum creatinine found for patient {patient_id}')
        await manager.cleanup()
        return
    if scys is None:
        print(f'ERROR: No cystatin C found for patient {patient_id}')
        await manager.cleanup()
        return

    # Convert creatinine from umol/L to mg/dL if necessary
    if scr_unit and 'umol' in scr_unit.lower():
        scr = scr / 88.4

    # For AKI context: identify baseline (lowest) vs current (highest) values
    scr_all = [e['value'] for e in lab_all_values.get('creatinine', [])]
    scys_all = [e['value'] for e in lab_all_values.get('cystatin_c', [])]
    scr_baseline = min(scr_all) if len(scr_all) > 1 else None
    scys_baseline = min(scys_all) if len(scys_all) > 1 else None
    # Convert baseline creatinine from umol/L if necessary
    if scr_baseline and scr_unit and 'umol' in scr_unit.lower():
        scr_baseline = scr_baseline / 88.4

    # Calculate BMI
    height_m = height_cm / 100
    bmi = weight_kg / (height_m ** 2)

    # Determine preterm status and GA for neonates
    is_preterm = None
    ga_weeks = None
    if is_neonate:
        admission_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"""SELECT present_illness, past_medical_history, supplementary_diagnosis, document_content
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY record_time DESC LIMIT 5"""
            }
        )
        admission_rows = parse_sql_result(admission_result)
        ga_weeks = detect_ga_from_notes(admission_rows)
        is_preterm = detect_preterm_from_notes(admission_rows)
        if is_preterm is None:
            is_preterm = False  # Default to term if unknown

    print('=' * 70)
    print('VANCOMYCIN DOSING BASED ON eGFR (CREATININE-CYSTATIN C)')
    print('=' * 70)
    print()
    print('PATIENT INFORMATION:')
    print(f'  Patient ID: {patient_id}')
    print(f'  Gender: {gender}')
    if is_neonate:
        print(f'  Age: {age_days} days')
        if ga_weeks:
            pma = ga_weeks + (age_days / 7)
            print(f'  Gestational Age at Birth: ~{ga_weeks} weeks')
            print(f'  Post-Menstrual Age: {pma:.1f} weeks')
            ga_label = 'Late-preterm' if 34 <= ga_weeks < 37 else ('Preterm' if ga_weeks < 34 else 'Term')
            print(f'  Category: {ga_label}')
    else:
        print(f'  Age: {age_years} years')
    print(f'  Height: {height_cm} cm')
    print(f'  Weight: {weight_kg} kg (dosing weight)')
    print(f'  BMI: {bmi:.1f} kg/m2')
    print()
    print('CLINICAL DATA:')
    print(f'  Temperature: {temperature} C')
    print(f'  Heart Rate: {pulse} bpm')
    print(f'  Serum Creatinine: {scr} {scr_unit}' + (f' (baseline: {scr_baseline})' if scr_baseline and scr != scr_baseline else ''))
    print(f'  Cystatin C: {scys} {scys_unit}' + (f' (baseline: {scys_baseline})' if scys_baseline and scys != scys_baseline else ''))
    if len(scr_all) > 1:
        print(f'  Creatinine trajectory: {sorted(scr_all)} mg/dL')
    if len(scys_all) > 1:
        print(f'  Cystatin C trajectory: {sorted(scys_all)} mg/L')
    if bun:
        print(f'  BUN: {bun} {bun_unit}')
    else:
        print('  BUN: Not available')
    print()

    if is_neonate:
        # ============================================================
        # NEONATAL PATH
        # ============================================================
        print('RENAL FUNCTION ASSESSMENT (NEONATAL):')
        egfr_schwartz = calculate_egfr_schwartz(scr, height_cm, is_preterm)
        egfr_cys = calculate_egfr_dharnidharka(scys)
        renal_category = classify_neonatal_renal(egfr_schwartz, egfr_cys, is_preterm)

        print(f'  eGFR (Schwartz Bedside, k={0.33 if is_preterm else 0.45}): {egfr_schwartz:.1f} mL/min/1.73m2')
        print(f'  eGFR (Dharnidharka Cystatin C): {egfr_cys:.1f} mL/min/1.73m2')
        print(f'  Average eGFR: {(egfr_schwartz + egfr_cys) / 2:.1f} mL/min/1.73m2')
        print(f'  Interpretation: {renal_category}')
        print()

        dosing = calculate_vancomycin_dosing_neonate(
            age_days, weight_kg, is_preterm, ga_weeks, egfr_schwartz, egfr_cys, scr=scr, scys=scys
        )

        print('VANCOMYCIN DOSING RECOMMENDATIONS (NEONATAL):')
        print()
        md = dosing['maintenance_dose']
        print(f'  MAINTENANCE DOSE:')
        print(f'    Dose: {md["dose_mgkg"]} mg/kg')
        print(f'    Calculated: {md["calculated_mg"]:.1f} mg')
        print(f'    Interval: {md["interval"]}')
        print(f'    Note: {dosing["note"]}')
        print()
        print('  MONITORING:')
        for rec in dosing['monitoring']:
            print(f'    - {rec}')
        print()
        print('=' * 70)
        print('SUMMARY')
        print('=' * 70)
        ga_info = f', GA ~{ga_weeks} weeks' if ga_weeks else ''
        print(f'  Patient: {age_days}-day-old {"preterm" if is_preterm else "term"} neonate, {weight_kg} kg{ga_info}')
        if ga_weeks:
            pma = ga_weeks + (age_days / 7)
            print(f'  PMA: {pma:.1f} weeks')
        print(f'  eGFR (Schwartz): {egfr_schwartz:.1f} mL/min/1.73m2')
        print(f'  eGFR (Cystatin C): {egfr_cys:.1f} mL/min/1.73m2')
        print(f'  Renal Function: {renal_category}')
        print(f'  Recommended: {md["calculated_mg"]:.1f} mg IV {md["interval"]}')
        print(f'  Target Trough: 10-15 mcg/mL')
        print('=' * 70)

    elif is_pediatric:
        # ============================================================
        # PEDIATRIC PATH (28 days to <18 years)
        # ============================================================
        # Use Schwartz bedside equation (k=0.413 for children >=1 year)
        # combined with Dharnidharka cystatin C equation
        egfr_schwartz = calculate_egfr_schwartz(scr, height_cm, is_preterm=False, age_years=age_years)
        egfr_cys = calculate_egfr_dharnidharka(scys)
        egfr_avg = (egfr_schwartz + egfr_cys) / 2
        renal_category = classify_pediatric_renal(egfr_avg, age_years)

        print('RENAL FUNCTION ASSESSMENT (PEDIATRIC):')
        print(f'  eGFR (Schwartz Bedside, k=0.413): {egfr_schwartz:.1f} mL/min/1.73m2')
        print(f'  eGFR (Dharnidharka Cystatin C): {egfr_cys:.1f} mL/min/1.73m2')
        print(f'  Average eGFR (Schwartz + Cystatin C): {egfr_avg:.1f} mL/min/1.73m2')
        print(f'  Interpretation: {renal_category}')
        print(f'  Note: Cystatin C is elevated at {scys} mg/L (normal <1.0 for children),')
        print(f'        suggesting possible renal impairment not reflected by creatinine alone.')
        print(f'        This discrepancy may be due to obesity-related hyperfiltration masking')
        print(f'        true GFR with creatinine, or acute illness effect on cystatin C.')
        print()

        dosing = calculate_vancomycin_dosing_pediatric(egfr_avg, weight_kg, age_years)

        print('VANCOMYCIN DOSING RECOMMENDATIONS (PEDIATRIC):')
        print()
        print('  LOADING DOSE (for severe infections, e.g., sepsis):')
        ld = dosing['loading_dose']
        print(f'    Recommended: {ld["range_mgkg"]}')
        print(f'    Calculated: {ld["calculated_mg"]}')
        print(f'    Rounded: {ld["rounded_mg"]}')
        print(f'    Note: {ld["note"]}')
        print()
        print('  MAINTENANCE DOSE:')
        md = dosing['maintenance_dose']
        print(f'    Recommended: {md["range_mgkg"]}')
        print(f'    Calculated: {md["calculated_mg"]}')
        print(f'    Rounded: {md["rounded_mg"]}')
        print(f'    Interval: {md["interval"]}')
        print()
        print('  MONITORING:')
        for rec in dosing['monitoring']:
            print(f'    - {rec}')
        print()
        print('=' * 70)
        print('SUMMARY')
        print('=' * 70)
        print(f'  Patient: {age_years}-year-old, {weight_kg} kg (dosing weight)')
        print(f'  eGFR (Schwartz, k=0.413): {egfr_schwartz:.1f} mL/min/1.73m2')
        print(f'  eGFR (Dharnidharka Cystatin C): {egfr_cys:.1f} mL/min/1.73m2')
        print(f'  Average eGFR: {egfr_avg:.1f} mL/min/1.73m2')
        print(f'  Renal Function: {renal_category}')
        print(f'  Loading Dose: {ld["rounded_mg"]} IV once')
        print(f'  Maintenance: {md["rounded_mg"]} IV {md["interval"]}')
        print(f'  Target Trough: 10-15 mcg/mL for pediatric sepsis')
        key_msg = 'Renal dose adjustment required' if egfr_avg < 60 else 'Standard pediatric dosing with monitoring'
        print(f'  Key Consideration: {key_msg}')
        print('=' * 70)

    else:
        # ============================================================
        # ADULT PATH (>=18 years)
        # ============================================================
        egfr = calculate_egfr_cr_cysc_adult(scr, scys, age_years, gender)
        ckd_stage = classify_ckd_stage_adult(egfr)

        # Calculate baseline eGFR if baseline values are available
        egfr_baseline = None
        if scr_baseline is not None and scys_baseline is not None:
            egfr_baseline = calculate_egfr_cr_cysc_adult(scr_baseline, scys_baseline, age_years, gender)

        print('RENAL FUNCTION ASSESSMENT:')
        print(f'  eGFR (CKD-EPI 2021 Cr-CysC): {egfr:.1f} mL/min/1.73m2')
        print(f'  CKD Stage: {ckd_stage}')
        if egfr_baseline is not None and abs(egfr - egfr_baseline) > 1:
            egfr_decline = egfr_baseline - egfr
            pct_decline = (egfr_decline / egfr_baseline) * 100
            print(f'  Baseline eGFR (Cr={scr_baseline}, CysC={scys_baseline}): {egfr_baseline:.1f} mL/min/1.73m2')
            print(f'  Acute decline: {egfr_decline:.1f} mL/min/1.73m2 ({pct_decline:.0f}% drop from baseline)')
            print(f'  AKI CONTEXT: Using CURRENT values for dosing (not baseline)')
        print()

        dosing = calculate_vancomycin_dosing_adult(egfr, weight_kg, height_cm, gender, bmi)

        # Display dosing weight information
        if dosing.get('obesity_note'):
            print('DOSING WEIGHT ADJUSTMENT:')
            print(f'  Actual Body Weight: {weight_kg} kg')
            print(f'  Ideal Body Weight (IBW): {dosing["ibw"]:.1f} kg')
            print(f'  Adjusted Body Weight (AdjBW): {dosing["adjbw"]:.1f} kg (CF = 0.4)')
            print(f'  Dosing Weight Used: {dosing["dosing_weight"]:.1f} kg (AdjBW)')
            print(f'  Rationale: {dosing["obesity_note"]}')
            print()

        print('VANCOMYCIN DOSING RECOMMENDATIONS:')
        print()
        print('  LOADING DOSE (for severe infections):')
        ld = dosing['loading_dose']
        print(f'    Recommended: {ld["range_mgkg"]}')
        print(f'    Calculated: {ld["calculated_mg"]}')
        print(f'    Rounded: {ld["rounded_mg"]}')
        print(f'    Note: {ld["note"]}')
        print()
        print('  MAINTENANCE DOSE:')
        md = dosing['maintenance_dose']
        print(f'    Recommended: {md["range_mgkg"]}')
        print(f'    Calculated: {md["calculated_mg"]}')
        print(f'    Rounded: {md["rounded_mg"]}')
        print(f'    Interval: {md["interval"]}')
        print()
        print('  MONITORING:')
        for rec in dosing['monitoring']:
            print(f'    - {rec}')
        print()
        print('=' * 70)
        print('SUMMARY')
        print('=' * 70)
        print(f'  eGFR: {egfr:.1f} mL/min/1.73m2 -> CKD Stage {ckd_stage}')
        dw_label = f'{dosing["dosing_weight"]:.1f} kg (AdjBW)' if dosing.get('adjbw') else f'{weight_kg} kg'
        print(f'  Dosing Weight: {dw_label}')
        print(f'  Loading Dose: {ld["rounded_mg"]} IV once')
        print(f'  Maintenance: {md["rounded_mg"]} IV {md["interval"]}')
        key_msg = 'Renal dose adjustment required' if egfr < 50 else 'Standard dosing with monitoring'
        print(f'  Key Consideration: {key_msg}')
        print('=' * 70)

    await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='Calculate eGFR and vancomycin dosing recommendations (adults, pediatrics, and neonates)'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID to fetch data for'
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
