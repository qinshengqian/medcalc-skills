#!/usr/bin/env python3
"""
CDC/NCHS Infant Length for Age Percentiles (<36 months) Calculator

Calculates length-for-age percentile and Z-score for infants under 36 months
using CDC/NCHS 2000 Growth Charts LMS method.
Supports corrected age for premature infants.
"""

import argparse
import math
import os
import re
import json
import asyncio
from datetime import date, datetime, timedelta
from mymcp.manager import MCPManager


# CDC/NCHS 2000 LMS parameters for Male Length-for-Age (Birth to 36 months)
# Source: CDC Percentile Data Files with LMS Values
# Age in months: (L, M, S)
MALE_LMS = {
    0: (1.0, 49.4745, 0.03790),
    1: (1.0, 53.6963, 0.03846),
    2: (1.0, 57.7297, 0.03954),
    3: (1.0, 60.9596, 0.04014),
    4: (1.0, 63.5497, 0.04060),
    5: (1.0, 65.6865, 0.04097),
    6: (1.0, 67.4353, 0.04130),
    7: (1.0, 68.9015, 0.04159),
    8: (1.0, 70.1518, 0.04187),
    9: (1.0, 71.2246, 0.04215),
    10: (1.0, 72.1655, 0.04242),
    11: (1.0, 73.0006, 0.04269),
    12: (1.0, 73.7448, 0.04296),
    15: (1.0, 75.7246, 0.04374),
    18: (1.0, 77.2496, 0.04449),
    21: (1.0, 78.5897, 0.04519),
    24: (1.0, 79.8777, 0.04585),
    27: (1.0, 81.1381, 0.04649),
    30: (1.0, 82.3508, 0.04713),
    33: (1.0, 83.5293, 0.04776),
    36: (1.0, 84.6757, 0.04839),
}

# CDC/NCHS 2000 LMS parameters for Female Length-for-Age (Birth to 36 months)
FEMALE_LMS = {
    0: (1.0, 49.0799, 0.03790),
    1: (1.0, 53.0201, 0.03857),
    2: (1.0, 56.8766, 0.03972),
    3: (1.0, 59.9992, 0.04049),
    4: (1.0, 62.5309, 0.04100),
    5: (1.0, 64.5710, 0.04141),
    6: (1.0, 66.2549, 0.04179),
    7: (1.0, 67.6900, 0.04216),
    8: (1.0, 68.9173, 0.04253),
    9: (1.0, 69.9654, 0.04290),
    10: (1.0, 70.8853, 0.04327),
    11: (1.0, 71.6860, 0.04364),
    12: (1.0, 72.4034, 0.04400),
    15: (1.0, 74.2384, 0.04482),
    18: (1.0, 75.7034, 0.04559),
    21: (1.0, 76.9771, 0.04633),
    24: (1.0, 78.1359, 0.04706),
    27: (1.0, 79.2329, 0.04778),
    30: (1.0, 80.2797, 0.04849),
    33: (1.0, 81.2870, 0.04920),
    36: (1.0, 82.2597, 0.04990),
}


def interpolate_lms(age_months, lms_table):
    """Interpolate LMS parameters for a given age in months using linear interpolation."""
    ages = sorted(lms_table.keys())

    if age_months <= ages[0]:
        return lms_table[ages[0]]
    if age_months >= ages[-1]:
        return lms_table[ages[-1]]

    # Find bracketing ages
    lower_age = None
    upper_age = None
    for i, a in enumerate(ages):
        if a <= age_months:
            lower_age = a
        if a >= age_months and upper_age is None:
            upper_age = a

    if lower_age == upper_age:
        return lms_table[lower_age]

    # Linear interpolation
    frac = (age_months - lower_age) / (upper_age - lower_age)
    L_low, M_low, S_low = lms_table[lower_age]
    L_high, M_high, S_high = lms_table[upper_age]

    L = L_low + frac * (L_high - L_low)
    M = M_low + frac * (M_high - M_low)
    S = S_low + frac * (S_high - S_low)

    return (L, M, S)


def calculate_percentile(length_cm, age_months, sex):
    """
    Calculate Z-score and percentile for infant length-for-age using CDC/NCHS LMS method.

    Args:
        length_cm: Recumbent length in centimeters
        age_months: Age in months (corrected or chronological as appropriate)
        sex: 'Male' or 'Female'

    Returns:
        tuple: (z_score, percentile)
    """
    lms_table = MALE_LMS if sex.lower() in ['male', 'm'] else FEMALE_LMS

    L, M, S = interpolate_lms(age_months, lms_table)

    # Compute Z-score using LMS formula
    if L != 0:
        z_score = ((length_cm / M) ** L - 1) / (L * S)
    else:
        z_score = math.log(length_cm / M) / S

    # Convert Z-score to percentile using standard normal CDF approximation
    percentile = 0.5 * (1 + math.erf(z_score / math.sqrt(2))) * 100

    return z_score, percentile


def parse_sql_result(result):
    """Parse SQL result from MCP manager.execute(). Handles both string and dict returns."""
    if result is None:
        return []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list):
                if parsed and isinstance(parsed[0], dict) and 'result' in parsed[0]:
                    rows = parsed[0]['result']
                    if isinstance(rows, str):
                        rows = json.loads(rows)
                    return rows if isinstance(rows, list) else []
                return parsed
            return parsed if isinstance(parsed, list) else []
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(result, dict):
        if 'result' in result:
            rows = result['result']
            if isinstance(rows, str):
                try:
                    rows = json.loads(rows)
                except (json.JSONDecodeError, TypeError):
                    return []
            return rows if isinstance(rows, list) else []
        return [result] if isinstance(result, dict) else []
    return []


def extract_ga_weeks(text):
    """Extract gestational age at birth in weeks from clinical text."""
    patterns = [
        r'born\s+at\s+(\d+)(?:\+\d+)?\s+weeks',
        r'(\d+)(?:\+\d+)?\s+weeks\s+gestation',
        r'gestation(?:\s+of)?\s+(\d+)(?:\+\d+)?\s+weeks',
        r'(\d+)(?:\+\d+)?\s+weeks\s+gestational\s+age',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def extract_edd(text):
    """Extract expected due date from clinical text."""
    patterns = [
        r'(?:EDD|expected\s+due\s+date)[\s:]+(\d{4}-\d{2}-\d{2})',
        r'due\s+date[:\s]+(\d{4}-\d{2}-\d{2})',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return datetime.strptime(match.group(1), '%Y-%m-%d').date()
            except ValueError:
                continue
    return None


def extract_recumbent_length(text):
    """Extract recumbent length from clinical text (for infants <36 months)."""
    patterns = [
        r'recumbent\s+length\s+([\d.]+)\s*cm',
        r'recumbent\s+length[:\s]+([\d.]+)',
        r'supine\s+length\s+([\d.]+)\s*cm',
        r'supine\s+length[:\s]+([\d.]+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


async def main_async(patient_id):
    """Main async function to query EHR and calculate length-for-age percentile."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get patient demographics
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )

        demo_rows = parse_sql_result(demo_result)
        if not demo_rows:
            print(f"Error: No patient found with ID {patient_id}")
            return

        demo_data = demo_rows[0]
        sex = demo_data.get('gender', '')
        birth_date_str = demo_data.get('birth_date', '')
        birth_date = None

        # Parse birth_date if available
        if birth_date_str is not None and birth_date_str != '':
            try:
                birth_date = datetime.strptime(str(birth_date_str), '%Y-%m-%d').date()
            except (ValueError, TypeError):
                birth_date = None

        # Handle NULL birth_date by deriving from visit_inpatient age data
        if birth_date is None:
            vi_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""SELECT patient_id, patient_age, patient_age_unit, admission_time
                               FROM visit_inpatient
                               WHERE patient_id = '{patient_id}'
                               ORDER BY admission_time DESC LIMIT 1"""
                }
            )
            vi_rows = parse_sql_result(vi_result)
            if vi_rows:
                vi_data = vi_rows[0]
                age_val = vi_data.get('patient_age')
                age_unit = str(vi_data.get('patient_age_unit', '') or '').lower()
                adm_time_str = str(vi_data.get('admission_time', ''))

                adm_time = None
                for fmt in ['%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d']:
                    try:
                        adm_time = datetime.strptime(adm_time_str, fmt)
                        break
                    except ValueError:
                        continue

                if age_val is not None and adm_time is not None:
                    age_val = int(age_val)
                    # For corrected age, we derive DOB by subtracting corrected age in months
                    # This is an approximation since we need GA to get true chronological age
                    if 'month' in age_unit:
                        birth_date = adm_time.date() - timedelta(days=int(age_val * 30.4375))
                    elif 'year' in age_unit:
                        birth_date = adm_time.date() - timedelta(days=int(age_val * 365.25))
                    elif 'day' in age_unit:
                        birth_date = adm_time.date() - timedelta(days=age_val)
                    else:
                        print(f"Error: Cannot determine birth date from age unit '{age_unit}'")
                        return
                    print(f"Note: Birth date derived from visit_inpatient age ({age_val} {age_unit}) = {birth_date}")
                else:
                    print("Error: Cannot determine birth date - no age or admission time found.")
                    return
            else:
                print("Error: No visit_inpatient data found and birth_date is NULL.")
                return

        print(f"Patient ID: {patient_id}")
        print(f"Sex: {sex}")
        print(f"Birth Date: {birth_date}")

        # Step 2: Get clinical text from examination report (for EDD/GA only)
        edd_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, intact_exam_report, medical_history, exam_findings, exam_conclusion
                           FROM examination_report
                           WHERE patient_id = '{patient_id}'
                           LIMIT 1"""
            }
        )

        edd_date = None
        ga_weeks = None

        edd_rows = parse_sql_result(edd_result)
        if edd_rows:
            report = edd_rows[0]
            text = (report.get('intact_exam_report', '') or '') + ' ' + (report.get('medical_history', '') or '') + ' ' + (report.get('exam_findings', '') or '') + ' ' + (report.get('exam_conclusion', '') or '')

            edd_date = extract_edd(text)
            ga_weeks = extract_ga_weeks(text)

        # Also check admission_record for EDD and GA if not found
        if edd_date is None or ga_weeks is None:
            adm_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""SELECT patient_id, present_illness, past_medical_history
                               FROM admission_record
                               WHERE patient_id = '{patient_id}'
                               LIMIT 1"""
                }
            )
            adm_rows = parse_sql_result(adm_result)
            if adm_rows:
                adm_record = adm_rows[0]
                adm_text = (adm_record.get('present_illness', '') or '') + ' ' + (adm_record.get('past_medical_history', '') or '')
                if edd_date is None:
                    edd_date = extract_edd(adm_text)
                if ga_weeks is None:
                    ga_weeks = extract_ga_weeks(adm_text)

        # Step 3: Get vital signs / length measurements (primary data source for measurements)
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, measure_time, height, weight
                           FROM vital_signs
                           WHERE patient_id = '{patient_id}'
                           AND height IS NOT NULL
                           ORDER BY measure_time"""
            }
        )

        measurements = []
        vs_rows = parse_sql_result(vs_result)
        for row in vs_rows:
            try:
                mt_str = row.get('measure_time', '')
                measure_time = None
                for fmt in ['%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d']:
                    try:
                        measure_time = datetime.strptime(mt_str, fmt)
                        break
                    except ValueError:
                        continue
                if measure_time is None:
                    continue
                height_str = str(row['height']).strip()
                height_str = re.sub(r'[a-zA-Z]', '', height_str).strip()
                height_cm = float(height_str)
                weight_str = str(row.get('weight', '')).strip()
                weight_str = re.sub(r'[a-zA-Z]', '', weight_str).strip()
                weight_kg = float(weight_str) if weight_str else None
                measurements.append({
                    'measure_time': measure_time,
                    'height_cm': height_cm,
                    'weight_kg': weight_kg,
                    'length_source': 'vital_signs (standing height)'
                })
            except (ValueError, TypeError, KeyError):
                continue

        # Also check examination_report for recumbent length (preferred for infants <36 months)
        # Recumbent length is the standard measurement for the CDC infant length-for-age chart
        recumbent_length = None
        exam_report_text = ''
        if edd_rows:
            report = edd_rows[0]
            exam_report_text = (report.get('intact_exam_report', '') or '') + ' ' + (report.get('exam_findings', '') or '')
            recumbent_length = extract_recumbent_length(exam_report_text)

        if recumbent_length is not None and measurements:
            # Override the latest measurement's height with recumbent length if available
            # since recumbent length is the standard for infants <36 months
            latest = measurements[-1]
            latest['height_cm'] = recumbent_length
            latest['length_source'] = 'examination_report (recumbent length)'
            print(f"Note: Using recumbent length ({recumbent_length} cm) from examination_report "
                  f"instead of standing height from vital_signs for latest measurement.")

        if not measurements:
            print("Error: No length measurements found in vital_signs.")
            return

        # Step 4: Calculate prematurity
        FULL_TERM_WEEKS = 40
        weeks_premature = 0
        prematurity_source = 'none'

        if ga_weeks is not None and ga_weeks < FULL_TERM_WEEKS:
            weeks_premature = FULL_TERM_WEEKS - ga_weeks
            prematurity_source = f'GA={ga_weeks} weeks'
        elif edd_date is not None and birth_date is not None:
            prematurity_days = (edd_date - birth_date).days
            if prematurity_days > 0:
                edd_based_weeks = prematurity_days / 7
                if edd_based_weeks < 20:
                    weeks_premature = edd_based_weeks
                    prematurity_source = f'EDD={edd_date}'
                else:
                    print(f"Warning: EDD-based prematurity ({edd_based_weeks:.1f} weeks) seems incorrect.")

        print(f"EDD: {edd_date}")
        print(f"Gestational Age at Birth: {ga_weeks} weeks" if ga_weeks else "Gestational Age at Birth: Not found")
        print(f"Weeks Premature: {weeks_premature:.1f} (source: {prematurity_source})")

        # Step 5: Age correction guidance
        # Standard practice: correct for prematurity until 24 months chronological age
        # After 24 months, use chronological age without correction
        CORRECTION_CUTOFF_MONTHS = 24

        if weeks_premature > 0:
            print(f"\n--- Age Correction Guidance ---")
            print(f"Born {weeks_premature:.0f} weeks premature. Standard practice: correct age for prematurity")
            print(f"until {CORRECTION_CUTOFF_MONTHS} months chronological age, then use chronological age.")

        # Step 6: Process all serial measurements and calculate percentiles
        print(f"\n--- Serial Length-for-Age Assessment (Growth Trajectory) ---")
        header = f"{'Date':<12} {'Len(cm)':<10} {'ChronoAge':<12} {'AgeUsed':<16} {'Z-score':<10} {'Pctl':<8} {'Interpretation'}"
        print(header)
        print('-' * len(header))

        for m in measurements:
            chrono_age_days = (m['measure_time'].date() - birth_date).days
            chrono_age_months = chrono_age_days / 30.4375
            corrected_age_months = chrono_age_months - (weeks_premature / 4.345)

            # Determine which age to use for plotting
            # Correct for prematurity if chrono age < 24 months; otherwise use chronological age
            if weeks_premature > 0 and chrono_age_months < CORRECTION_CUTOFF_MONTHS:
                age_for_plot = corrected_age_months
                age_label = f"Corr {corrected_age_months:.1f}mo"
            else:
                age_for_plot = chrono_age_months
                age_label = f"Chrono {chrono_age_months:.1f}mo"

            if age_for_plot < 0:
                age_for_plot = 0

            if age_for_plot <= 36:
                z_score, percentile = calculate_percentile(m['height_cm'], age_for_plot, sex)

                if percentile < 3:
                    interp = "Below 3rd pctl"
                elif percentile < 5:
                    interp = "3rd-5th pctl"
                elif percentile <= 97:
                    interp = "Normal range"
                else:
                    interp = ">97th pctl"

                print(f"{m['measure_time'].strftime('%Y-%m-%d'):<12} {m['height_cm']:<10.1f} {chrono_age_months:<12.1f} {age_label:<16} {z_score:<10.2f} {percentile:<8.1f} {interp}")
            else:
                print(f"{m['measure_time'].strftime('%Y-%m-%d'):<12} {m['height_cm']:<10.1f} {chrono_age_months:<12.1f} {age_label:<16} {'N/A':<10} {'N/A':<8} >36mo, chart N/A")

        # Step 7: Detailed assessment of the LATEST measurement
        latest = measurements[-1]
        chrono_age_days = (latest['measure_time'].date() - birth_date).days
        chrono_age_months = chrono_age_days / 30.4375
        corrected_age_months = chrono_age_months - (weeks_premature / 4.345)

        # Determine age to use for latest measurement
        if weeks_premature > 0 and chrono_age_months < CORRECTION_CUTOFF_MONTHS:
            age_for_plot = corrected_age_months
            age_type = "corrected"
        else:
            age_for_plot = chrono_age_months
            age_type = "chronological"

        print(f"\n--- Current Assessment (Latest Measurement) ---")
        print(f"Date: {latest['measure_time'].strftime('%Y-%m-%d')}")
        print(f"Length: {latest['height_cm']:.1f} cm")
        if latest['weight_kg'] is not None:
            print(f"Weight: {latest['weight_kg']:.1f} kg")
        print(f"Chronological Age: {chrono_age_months:.1f} months")
        if weeks_premature > 0:
            print(f"Corrected Age: {corrected_age_months:.1f} months")
            if chrono_age_months >= CORRECTION_CUTOFF_MONTHS:
                print(f"Age correction NO LONGER INDICATED (chronological age >= {CORRECTION_CUTOFF_MONTHS} months).")
                print(f"Using chronological age for growth chart plotting.")
            else:
                print(f"Age correction IS indicated (chronological age < {CORRECTION_CUTOFF_MONTHS} months).")
                print(f"Using corrected age for growth chart plotting.")
        print(f"Age used for plotting: {age_for_plot:.1f} months ({age_type})")

        if age_for_plot <= 36:
            z_score, percentile = calculate_percentile(latest['height_cm'], age_for_plot, sex)
            print(f"Z-score: {z_score:.2f}")
            print(f"Percentile: {percentile:.1f}%")

            # Interpretation
            print(f"\n--- Interpretation ---")
            if percentile < 3:
                print("Below 3rd percentile - may indicate faltering growth/stunting; further evaluation warranted.")
            elif percentile < 5:
                print("3rd-5th percentile - borderline; monitor closely.")
            elif percentile <= 97:
                print("Within normal range (3rd-97th percentile). Growth is appropriate for age.")
            else:
                print("Above 97th percentile - may indicate excessive linear growth.")

            # Additional context for preterm infants
            if weeks_premature > 0:
                if percentile >= 10:
                    print("For a preterm infant, this suggests appropriate catch-up growth in length.")
                else:
                    print("For a preterm infant, this may suggest incomplete catch-up growth; continued monitoring recommended.")
        else:
            print(f"Age ({age_for_plot:.1f} months) exceeds 36 months; infant length-for-age chart not applicable.")

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description='CDC/NCHS Infant Length for Age Percentiles Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID for EHR lookup')
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
