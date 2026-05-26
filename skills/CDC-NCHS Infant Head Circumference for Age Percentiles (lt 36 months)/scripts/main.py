#!/usr/bin/env python3
"""
CDC/NCHS Infant Head Circumference for Age Percentiles (<36 months) Calculator

Calculates head circumference-for-age percentile and Z-score for infants under 36 months
using CDC/NCHS 2000 Growth Charts LMS method.
Supports corrected age for premature infants.

LMS data source: https://www.cdc.gov/growthcharts/data/zscore/hcageinf.csv
"""

import argparse
import math
import os
import asyncio
import json
import re
from datetime import date, datetime, timedelta
from mymcp.manager import MCPManager


# CDC/NCHS 2000 LMS parameters for Male Head Circumference-for-Age (Birth to 36 months)
MALE_LMS = {
    0: (4.427825037, 35.81366835, 0.052172542),
    0.5: (4.310927464, 37.19361054, 0.047259148),
    1.5: (3.869576802, 39.20742929, 0.040947903),
    2.5: (3.305593039, 40.65233195, 0.037027722),
    3.5: (2.720590297, 41.76516959, 0.034364245),
    4.5: (2.16804824, 42.66116148, 0.032462175),
    5.5: (1.675465689, 43.40488731, 0.031064702),
    6.5: (1.255160322, 44.03609923, 0.03002267),
    7.5: (0.91054114, 44.58096912, 0.029242173),
    8.5: (0.639510474, 45.05761215, 0.028660454),
    9.5: (0.436978864, 45.4790756, 0.0282336),
    10.5: (0.296275856, 45.85505706, 0.027929764),
    11.5: (0.210107251, 46.19295427, 0.027725179),
    12.5: (0.171147024, 46.49853438, 0.027601686),
    13.5: (0.172393886, 46.77637684, 0.027545148),
    14.5: (0.207371541, 47.03017599, 0.027544382),
    15.5: (0.270226126, 47.2629533, 0.027590417),
    16.5: (0.355757274, 47.47720989, 0.02767598),
    17.5: (0.459407627, 47.67503833, 0.027795115),
    18.5: (0.577227615, 47.85820606, 0.0279429),
    19.5: (0.705826778, 48.02821867, 0.028115241),
    20.5: (0.842319055, 48.18636864, 0.028308707),
    21.5: (0.984266833, 48.3337732, 0.028520407),
    22.5: (1.129626698, 48.47140432, 0.028747896),
    23.5: (1.276691223, 48.60011223, 0.028989089),
    24.5: (1.424084853, 48.72064621, 0.029242207),
    25.5: (1.570621291, 48.83366629, 0.029505723),
    26.5: (1.715393998, 48.93976089, 0.029778323),
    27.5: (1.857652984, 49.03945383, 0.030058871),
    28.5: (1.996810563, 49.13321432, 0.030346384),
    29.5: (2.132411346, 49.22146409, 0.030640006),
    30.5: (2.264111009, 49.30458348, 0.030938992),
    31.5: (2.391658052, 49.38291658, 0.031242693),
    32.5: (2.514878222, 49.45677569, 0.031550537),
    33.5: (2.633661226, 49.526445, 0.031862026),
    34.5: (2.747949445, 49.59218385, 0.03217672),
    35.5: (2.857728375, 49.65422952, 0.032494231),
    36: (2.910932095, 49.68393611, 0.032653934),
}

# CDC/NCHS 2000 LMS parameters for Female Head Circumference-for-Age (Birth to 36 months)
FEMALE_LMS = {
    0: (-1.298749689, 34.7115617, 0.046905108),
    0.5: (-1.440271514, 36.03453876, 0.042999604),
    1.5: (-1.581016348, 37.97671987, 0.038067862),
    2.5: (-1.593136386, 39.3801263, 0.035079612),
    3.5: (-1.521492427, 40.46773733, 0.033096443),
    4.5: (-1.394565915, 41.34841008, 0.03170963),
    5.5: (-1.231713389, 42.0833507, 0.030709039),
    6.5: (-1.046582628, 42.71033603, 0.029974303),
    7.5: (-0.848932692, 43.25428882, 0.029430992),
    8.5: (-0.645779124, 43.73249646, 0.029030379),
    9.5: (-0.442165412, 44.15742837, 0.028739112),
    10.5: (-0.24163206, 44.53836794, 0.028533537),
    11.5: (-0.046673786, 44.88240562, 0.028396382),
    12.5: (0.141031094, 45.19507651, 0.028314722),
    13.5: (0.320403169, 45.48078147, 0.028278682),
    14.5: (0.490807133, 45.74307527, 0.028280585),
    15.5: (0.65193505, 45.98486901, 0.028314363),
    16.5: (0.803718086, 46.20857558, 0.028375159),
    17.5: (0.946259679, 46.41621635, 0.028459033),
    18.5: (1.079784984, 46.60950084, 0.028562759),
    19.5: (1.204602687, 46.78988722, 0.028683666),
    20.5: (1.321076285, 46.95862881, 0.028819525),
    21.5: (1.429602576, 47.11681039, 0.028968459),
    22.5: (1.530595677, 47.26537682, 0.029128879),
    23.5: (1.624475262, 47.40515585, 0.029299426),
    24.5: (1.71165803, 47.53687649, 0.029478937),
    25.5: (1.792551616, 47.66118396, 0.029666406),
    26.5: (1.867550375, 47.77865186, 0.02986096),
    27.5: (1.93703258, 47.8897923, 0.030061839),
    28.5: (2.001358669, 47.99506422, 0.030268375),
    29.5: (2.060870301, 48.09488048, 0.030479985),
    30.5: (2.115889982, 48.18961365, 0.03069615),
    31.5: (2.16672113, 48.2796011, 0.030916413),
    32.5: (2.21364844, 48.36514917, 0.031140368),
    33.5: (2.256943216, 48.44653703, 0.031367651),
    34.5: (2.296844024, 48.52401894, 0.031597939),
    35.5: (2.333589434, 48.59782828, 0.031830942),
    36: (2.350847202, 48.63342328, 0.031948378),
}


def parse_sql_result(result):
    """Parse SQL result from MCP manager.execute()."""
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


def interpolate_lms(age_months, lms_table):
    """Interpolate LMS parameters for a given age in months."""
    ages = sorted(lms_table.keys())
    if age_months <= ages[0]:
        return lms_table[ages[0]]
    if age_months >= ages[-1]:
        return lms_table[ages[-1]]
    lower_age = None
    upper_age = None
    for a in ages:
        if a <= age_months:
            lower_age = a
        if a >= age_months and upper_age is None:
            upper_age = a
    if lower_age == upper_age:
        return lms_table[lower_age]
    frac = (age_months - lower_age) / (upper_age - lower_age)
    L_low, M_low, S_low = lms_table[lower_age]
    L_high, M_high, S_high = lms_table[upper_age]
    L = L_low + frac * (L_high - L_low)
    M = M_low + frac * (M_high - M_low)
    S = S_low + frac * (S_high - S_low)
    return (L, M, S)


def calculate_percentile(hc_cm, age_months, sex):
    """Calculate Z-score and percentile for infant head circumference-for-age."""
    lms_table = MALE_LMS if sex.lower() in ['male', 'm'] else FEMALE_LMS
    L, M, S = interpolate_lms(age_months, lms_table)
    if L != 0:
        z_score = ((hc_cm / M) ** L - 1) / (L * S)
    else:
        z_score = math.log(hc_cm / M) / S
    percentile = 0.5 * (1 + math.erf(z_score / math.sqrt(2))) * 100
    return z_score, percentile


async def main_async(patient_id):
    """Main async function to query EHR and calculate head circumference-for-age percentiles."""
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
        if birth_date_str:
            birth_date = datetime.strptime(birth_date_str, '%Y-%m-%d').date()

        # Fallback: derive birth_date from visit_inpatient if null
        if birth_date is None:
            vi_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"SELECT patient_age, patient_age_unit, admission_time FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time LIMIT 1"
                }
            )
            vi_rows = parse_sql_result(vi_result)
            if vi_rows:
                vi_data = vi_rows[0]
                age_val = vi_data.get('patient_age')
                age_unit = vi_data.get('patient_age_unit', '')
                adm_time_str = vi_data.get('admission_time', '')
                if age_val is not None and adm_time_str:
                    try:
                        adm_dt = datetime.strptime(adm_time_str[:10], '%Y-%m-%d').date()
                    except (ValueError, TypeError):
                        adm_dt = None
                    if adm_dt:
                        age_val = float(age_val)
                        if 'month' in age_unit.lower():
                            birth_date = adm_dt - timedelta(days=age_val * 30.4375)
                        elif 'year' in age_unit.lower():
                            birth_date = adm_dt - timedelta(days=age_val * 365.25)
                        elif 'week' in age_unit.lower():
                            birth_date = adm_dt - timedelta(weeks=age_val)
                        elif 'day' in age_unit.lower():
                            birth_date = adm_dt - timedelta(days=age_val)

        if birth_date is None:
            print(f"Error: Cannot determine birth date for patient {patient_id}")
            return

        print(f"Patient ID: {patient_id}")
        print(f"Sex: {sex}")
        print(f"Birth Date: {birth_date}")

        # Step 2: Get EDD from multiple sources
        edd_date = None

        # Check examination_report
        edd_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, intact_exam_report, medical_history, exam_findings, exam_conclusion
                           FROM examination_report
                           WHERE patient_id = '{patient_id}'"""
            }
        )

        edd_rows = parse_sql_result(edd_result)
        ga_weeks = None
        all_exam_text = ""
        if edd_rows:
            for report in edd_rows:
                text = ' '.join(filter(None, [
                    report.get('intact_exam_report', ''),
                    report.get('medical_history', ''),
                    report.get('exam_findings', ''),
                    report.get('exam_conclusion', '')
                ]))
                all_exam_text += ' ' + text
                if edd_date is None:
                    edd_match = re.search(r'(?:EDD|est(?:imated|expected)\s+due\s+date)[\s:]+(\d{4}-\d{2}-\d{2})', text, re.IGNORECASE)
                    if edd_match:
                        edd_date = datetime.strptime(edd_match.group(1), '%Y-%m-%d').date()
                    else:
                        ga_match = re.search(r'(\d+)\s*weeks?\s*gestation', text, re.IGNORECASE)
                        if ga_match:
                            ga_weeks = int(ga_match.group(1))
                            if ga_weeks < 37 and ga_weeks >= 20:
                                prematurity_weeks = 40 - ga_weeks
                                edd_date = birth_date + timedelta(weeks=prematurity_weeks)

        # Check admission_record for EDD
        if edd_date is None:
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
                adm_text = ' '.join(filter(None, [
                    adm_record.get('present_illness', ''),
                    adm_record.get('past_medical_history', '')
                ]))
                edd_match = re.search(r'(?:EDD|est(?:imated|expected)\s+due\s+date)[\s:]+(\d{4}-\d{2}-\d{2})', adm_text, re.IGNORECASE)
                if edd_match:
                    edd_date = datetime.strptime(edd_match.group(1), '%Y-%m-%d').date()
                else:
                    ga_match = re.search(r'(\d+)\s*weeks?\s*gestation', adm_text, re.IGNORECASE)
                    if ga_match:
                        ga_weeks = int(ga_match.group(1))
                        if ga_weeks < 37 and ga_weeks >= 20:
                            prematurity_weeks = 40 - ga_weeks
                            edd_date = birth_date + timedelta(weeks=prematurity_weeks)

        # Check diagnostic_record for gestational age
        if edd_date is None:
            diag_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""SELECT diagnosis_name FROM diagnostic_record
                               WHERE patient_id = '{patient_id}'"""
                }
            )
            diag_rows = parse_sql_result(diag_result)
            if diag_rows:
                for diag in diag_rows:
                    diag_text = diag.get('diagnosis_name', '')
                    ga_match = re.search(r'(\d+)\s*weeks?\s*gestation', diag_text, re.IGNORECASE)
                    if ga_match and ga_weeks is None:
                        ga_weeks = int(ga_match.group(1))
                        if ga_weeks < 37 and ga_weeks >= 20:
                            prematurity_weeks = 40 - ga_weeks
                            edd_date = birth_date + timedelta(weeks=prematurity_weeks)

        # Step 3: Calculate prematurity
        weeks_premature = 0
        if edd_date and birth_date:
            prematurity_days = (edd_date - birth_date).days
            if prematurity_days > 0:
                weeks_premature = prematurity_days / 7

        print(f"EDD: {edd_date}")
        print(f"Weeks Premature: {weeks_premature:.1f}")

        # Step 4: Collect all head circumference measurements
        hc_measurements = []  # (corrected_age_months, hc_cm, label)

        # Try vital_signs first
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT column_name FROM information_schema.columns
                           WHERE table_name = 'vital_signs'
                           AND column_name LIKE '%head%'"""
            }
        )
        vs_cols = parse_sql_result(vs_result)
        has_head_col = any(c.get('column_name', '').lower() == 'head_circumference' for c in vs_cols)

        if has_head_col:
            vs_hc_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""SELECT patient_id, measure_time, head_circumference
                               FROM vital_signs
                               WHERE patient_id = '{patient_id}'
                               AND head_circumference IS NOT NULL
                               ORDER BY measure_time"""
                }
            )
            vs_rows = parse_sql_result(vs_hc_result)
            for vs_row in vs_rows:
                hc_val = float(vs_row['head_circumference'])
                try:
                    m_date = datetime.strptime(vs_row['measure_time'], '%Y-%m-%dT%H:%M:%S').date()
                except (ValueError, TypeError):
                    try:
                        m_date = datetime.strptime(vs_row['measure_time'], '%Y-%m-%d %H:%M:%S').date()
                    except (ValueError, TypeError):
                        m_date = None
                if m_date:
                    chrono_days = (m_date - birth_date).days
                    chrono_mo = chrono_days / 30.4375
                    corr_mo = max(0, chrono_mo - (weeks_premature / 4.345))
                    hc_measurements.append((corr_mo, hc_val, f"{corr_mo:.1f} mo (corrected)"))

        # Get exam_time from examination_report for age calculation
        exam_time_str = None
        exam_result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT exam_time FROM examination_report
                           WHERE patient_id = '{patient_id}'
                           ORDER BY exam_time DESC LIMIT 1"""
            }
        )
        exam_time_rows = parse_sql_result(exam_result2)
        if exam_time_rows:
            exam_time_str = exam_time_rows[0].get('exam_time', '')

        # Helper to compute corrected age from a date string
        def compute_corrected_age_from_date(date_str):
            if not date_str or not birth_date:
                return None
            try:
                m_date = datetime.strptime(date_str[:10], '%Y-%m-%d').date()
            except (ValueError, TypeError):
                return None
            chrono_days = (m_date - birth_date).days
            chrono_mo = chrono_days / 30.4375
            corr_mo = max(0, chrono_mo - (weeks_premature / 4.345))
            return corr_mo

        # Search examination reports for serial head circumference data
        if all_exam_text:
            # Pattern: "X.X mo: ... head circumference YY.Y cm"
            serial_pattern = r'(\d+\.?\d*)\s*mo[^:]*:.*?head\s+circumference\s*([\d.]+)\s*cm'
            serial_matches = re.findall(serial_pattern, all_exam_text, re.IGNORECASE | re.DOTALL)
            if serial_matches:
                for age_str, hc_str in serial_matches:
                    corr_age = float(age_str)
                    hc_val = float(hc_str)
                    if not any(abs(m[0] - corr_age) < 0.1 and abs(m[1] - hc_val) < 0.1 for m in hc_measurements):
                        hc_measurements.append((corr_age, hc_val, f"{corr_age:.1f} mo (corrected)"))
            else:
                # Fallback: individual HC mentions - use exam_time for age
                hc_matches = re.findall(r'head\s+circumference\s*[\s:]*([\d.]+)\s*cm', all_exam_text, re.IGNORECASE)
                for hc_str in hc_matches:
                    hc_val = float(hc_str)
                    if not any(abs(m[1] - hc_val) < 0.1 for m in hc_measurements):
                        corr_age = compute_corrected_age_from_date(exam_time_str)
                        if corr_age is not None:
                            hc_measurements.append((corr_age, hc_val, f"{corr_age:.1f} mo (corrected)"))
                        else:
                            hc_measurements.append((None, hc_val, "unknown age"))

        # Also check admission_record
        if not hc_measurements:
            adm_result2 = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""SELECT patient_id, physical_examination, intact_physical_examination, admission_time
                               FROM admission_record
                               WHERE patient_id = '{patient_id}'
                               LIMIT 1"""
                }
            )
            adm_rows2 = parse_sql_result(adm_result2)
            if adm_rows2:
                adm_row = adm_rows2[0]
                adm_text = ' '.join(filter(None, [
                    adm_row.get('physical_examination', ''),
                    adm_row.get('intact_physical_examination', '')
                ]))
                hc_matches = re.findall(r'head\s+circumference\s*[\s:]*([\d.]+)\s*cm', adm_text, re.IGNORECASE)
                adm_time_str = adm_row.get('admission_time', '')
                for hc_str in hc_matches:
                    hc_val = float(hc_str)
                    if not any(abs(m[1] - hc_val) < 0.1 for m in hc_measurements):
                        corr_age = compute_corrected_age_from_date(adm_time_str)
                        if corr_age is not None:
                            hc_measurements.append((corr_age, hc_val, f"{corr_age:.1f} mo (corrected)"))
                        else:
                            hc_measurements.append((None, float(hc_str), "unknown age"))

        if not hc_measurements:
            print("Error: No head circumference measurement found in EHR")
            return

        # Sort by corrected age
        hc_measurements.sort(key=lambda x: x[0] if x[0] is not None else 999)

        # Step 5 & 6: Calculate percentiles for all measurements
        print(f"\n{'='*70}")
        print(f"CDC/NCHS Infant Head Circumference-for-Age Percentiles (<36 months)")
        print(f"{'='*70}")

        lms_table = MALE_LMS if sex.lower() in ['male', 'm'] else FEMALE_LMS

        results = []
        for corr_age, hc_cm, label in hc_measurements:
            if corr_age is None:
                continue
            if corr_age > 36:
                print(f"  Skipping {label}: corrected age >36 months, infant chart not applicable")
                continue
            z_score, percentile = calculate_percentile(hc_cm, corr_age, sex)
            L, M, S = interpolate_lms(corr_age, lms_table)
            results.append((corr_age, hc_cm, z_score, percentile, M, label))

        # Print detailed results
        for corr_age, hc_cm, z_score, percentile, M, label in results:
            print(f"\n--- {label} ---")
            print(f"  Head Circumference: {hc_cm} cm")
            print(f"  Corrected Age: {corr_age:.1f} months")
            print(f"  Median HC for age: {M:.1f} cm")
            print(f"  Difference from median: {hc_cm - M:.1f} cm")
            print(f"  Z-score: {z_score:.4f}")
            print(f"  Percentile: {percentile:.1f}%")
            if percentile < 3:
                print("  ALERT: Below 3rd percentile - microcephaly concern")
            elif percentile < 5:
                print("  WARNING: Below 5th percentile - borderline low, monitor closely")
            elif percentile > 97:
                print("  ALERT: Above 97th percentile - macrocephaly concern")
            elif percentile > 95:
                print("  WARNING: Above 95th percentile - borderline high, monitor closely")
            else:
                print("  Within normal range")

        # Summary table
        print(f"\n{'='*70}")
        print(f"SUMMARY - Head Circumference Trajectory")
        print(f"{'='*70}")
        print(f"{'Corrected Age':<18} {'HC (cm)':<12} {'Percentile':<15} {'Z-score':<12} {'Median HC':<12}")
        print(f"-" * 69)
        for corr_age, hc_cm, z_score, percentile, M, label in results:
            print(f"{corr_age:<18.1f} {hc_cm:<12.1f} {percentile:<15.1f} {z_score:<12.4f} {M:<12.1f}")

        # Prematurity correction guidance
        if weeks_premature > 0 and results:
            latest_corr_age = results[-1][0]
            print(f"\n--- Prematurity Correction Note ---")
            if latest_corr_age <= 24:
                print(f"At {latest_corr_age:.1f} months corrected age, prematurity correction IS recommended.")
                print("  AAP recommends correcting for prematurity up to 24 months corrected age for head circumference.")
            else:
                print(f"At {latest_corr_age:.1f} months corrected age, prematurity correction is generally no longer needed.")
                print("  AAP suggests correction is generally not needed beyond 24 months corrected age for head circumference.")

        # Overall trajectory assessment
        if len(results) >= 2:
            percentiles = [r[3] for r in results]
            min_pct = min(percentiles)
            max_pct = max(percentiles)
            print(f"\n--- Trajectory Assessment ---")
            if max_pct - min_pct <= 25:
                print(f"Head circumference tracking consistently (range: {min_pct:.1f}-{max_pct:.1f}th percentile).")
                print("  No concerning shifts in head growth pattern.")
            else:
                print(f"Head circumference percentile range: {min_pct:.1f}-{max_pct:.1f}th percentile.")
                print("  Consider reviewing for any crossing of growth channels.")
            all_normal = all(3 <= r[3] <= 97 for r in results)
            if all_normal:
                print("  All measurements within normal range (3rd-97th percentile).")
                print("  Head growth is appropriate; consistent with normal neurodevelopmental progress.")

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description='CDC/NCHS Infant Head Circumference for Age Percentiles Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID for EHR lookup')
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
