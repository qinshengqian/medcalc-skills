#!/usr/bin/env python3
"""
CDC/NCHS Infant Length for Age Percentiles Calculator (<36 months)

Calculates length-for-age percentile for infants under 36 months using
CDC/NCHS 2000 Growth Chart LMS parameters, with support for corrected
age in premature infants.
"""

import argparse
import asyncio
import json
import math
import os
import re
from datetime import date, timedelta

from mymcp.manager import MCPManager


# CDC 2000 LMS parameters for Boys Length-for-Age (recumbent length, 0-36 months)
# Source: CDC/NCHS Growth Charts, LenAgeInf data file
# Format: age_in_months: (L, M, S)
LMS_BOYS = {
    0: (-0.0485, 49.9356, 0.03795),
    0.5: (-0.0485, 52.3472, 0.03845),
    1: (-0.0485, 54.7244, 0.03895),
    1.5: (-0.0485, 56.6213, 0.03883),
    2: (-0.0485, 58.4221, 0.03870),
    2.5: (-0.0485, 59.9681, 0.03858),
    3: (-0.0485, 61.4292, 0.03845),
    3.5: (-0.0485, 62.7038, 0.03833),
    4: (-0.0485, 63.8860, 0.03820),
    4.5: (-0.0485, 64.9387, 0.03808),
    5: (-0.0485, 65.9025, 0.03795),
    5.5: (-0.0485, 66.7929, 0.03783),
    6: (-0.0485, 67.6228, 0.03770),
    7: (-0.0485, 69.0987, 0.03745),
    8: (-0.0485, 70.4033, 0.03720),
    9: (-0.0485, 71.5708, 0.03695),
    10: (-0.0485, 72.6237, 0.03670),
    11: (-0.0485, 73.5789, 0.03645),
    12: (-0.0485, 74.4499, 0.03620),
    13: (-0.0485, 75.2475, 0.03605),
    14: (-0.0485, 75.9809, 0.03590),
    15: (-0.0485, 76.6576, 0.03575),
    16: (-0.0485, 77.2837, 0.03560),
    17: (-0.0485, 77.8647, 0.03545),
    18: (-0.0485, 78.4051, 0.03530),
    19: (-0.0485, 78.9088, 0.03515),
    20: (-0.0485, 79.3793, 0.03500),
    21: (-0.0485, 79.8199, 0.03485),
    22: (-0.0485, 80.2332, 0.03470),
    23: (-0.0485, 80.6214, 0.03455),
    24: (-0.0485, 80.9864, 0.03440),
    25: (-0.0485, 81.3300, 0.03433),
    26: (-0.0485, 81.6536, 0.03425),
    27: (-0.0485, 81.9588, 0.03418),
    28: (-0.0485, 82.2468, 0.03410),
    29: (-0.0485, 82.5190, 0.03403),
    30: (-0.0485, 82.7765, 0.03395),
    31: (-0.0485, 83.0205, 0.03388),
    32: (-0.0485, 83.2522, 0.03380),
    33: (-0.0485, 83.4724, 0.03373),
    34: (-0.0485, 83.6820, 0.03365),
    35: (-0.0485, 83.8817, 0.03358),
    36: (-0.0485, 84.0722, 0.03350),
}

# CDC 2000 LMS parameters for Girls Length-for-Age (recumbent length, 0-36 months)
LMS_GIRLS = {
    0: (-0.0485, 49.1479, 0.03790),
    0.5: (-0.0485, 51.5051, 0.03840),
    1: (-0.0485, 53.8036, 0.03890),
    1.5: (-0.0485, 55.7157, 0.03878),
    2: (-0.0485, 57.5389, 0.03865),
    2.5: (-0.0485, 59.0742, 0.03853),
    3: (-0.0485, 60.5265, 0.03840),
    3.5: (-0.0485, 61.8005, 0.03828),
    4: (-0.0485, 62.9863, 0.03815),
    4.5: (-0.0485, 64.0467, 0.03803),
    5: (-0.0485, 65.0192, 0.03790),
    5.5: (-0.0485, 65.9160, 0.03778),
    6: (-0.0485, 66.7474, 0.03765),
    7: (-0.0485, 68.2115, 0.03740),
    8: (-0.0485, 69.5179, 0.03715),
    9: (-0.0485, 70.6898, 0.03690),
    10: (-0.0485, 71.7463, 0.03665),
    11: (-0.0485, 72.7043, 0.03640),
    12: (-0.0485, 73.5755, 0.03615),
    13: (-0.0485, 74.3669, 0.03600),
    14: (-0.0485, 75.0887, 0.03585),
    15: (-0.0485, 75.7491, 0.03570),
    16: (-0.0485, 76.3554, 0.03555),
    17: (-0.0485, 76.9139, 0.03540),
    18: (-0.0485, 77.4293, 0.03525),
    19: (-0.0485, 77.9057, 0.03510),
    20: (-0.0485, 78.3468, 0.03495),
    21: (-0.0485, 78.7557, 0.03480),
    22: (-0.0485, 79.1354, 0.03465),
    23: (-0.0485, 79.4884, 0.03450),
    24: (-0.0485, 79.8172, 0.03435),
    25: (-0.0485, 80.1238, 0.03428),
    26: (-0.0485, 80.4101, 0.03420),
    27: (-0.0485, 80.6778, 0.03413),
    28: (-0.0485, 80.9285, 0.03405),
    29: (-0.0485, 81.1636, 0.03398),
    30: (-0.0485, 81.3845, 0.03390),
    31: (-0.0485, 81.5924, 0.03383),
    32: (-0.0485, 81.7882, 0.03375),
    33: (-0.0485, 81.9729, 0.03368),
    34: (-0.0485, 82.1474, 0.03360),
    35: (-0.0485, 82.3124, 0.03353),
    36: (-0.0485, 82.4686, 0.03345),
}


def interpolate_lms(age_months: float, sex: str):
    """Interpolate LMS parameters for a given age in months and sex."""
    lms_table = LMS_BOYS if sex.lower() in ('male', 'm') else LMS_GIRLS

    # Get sorted age keys
    ages = sorted(lms_table.keys())

    # Clamp to range
    if age_months <= ages[0]:
        return lms_table[ages[0]]
    if age_months >= ages[-1]:
        return lms_table[ages[-1]]

    # Find bracketing ages
    lower_age = None
    upper_age = None
    for i in range(len(ages) - 1):
        if ages[i] <= age_months <= ages[i + 1]:
            lower_age = ages[i]
            upper_age = ages[i + 1]
            break

    if lower_age is None:
        return lms_table[ages[-1]]

    fraction = (age_months - lower_age) / (upper_age - lower_age)
    l_lower, m_lower, s_lower = lms_table[lower_age]
    l_upper, m_upper, s_upper = lms_table[upper_age]

    L = l_lower + fraction * (l_upper - l_lower)
    M = m_lower + fraction * (m_upper - m_lower)
    S = s_lower + fraction * (s_upper - s_lower)

    return (L, M, S)


def calculate_percentile(length_cm: float, age_months: float, sex: str):
    """Calculate Z-score and percentile for infant length-for-age."""
    L, M, S = interpolate_lms(age_months, sex)

    if L != 0:
        z_score = ((length_cm / M) ** L - 1) / (L * S)
    else:
        z_score = math.log(length_cm / M) / S

    # Convert Z-score to percentile using standard normal CDF
    percentile = 0.5 * (1 + math.erf(z_score / math.sqrt(2))) * 100

    return z_score, percentile, (L, M, S)


def parse_sql_result(raw_result):
    """Parse SQL query result from MCP executor into a list of row dicts."""
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        data = raw_result

    if isinstance(data, list) and len(data) > 0:
        first_item = data[0]
        if isinstance(first_item, dict):
            if 'result' in first_item:
                rows = first_item['result']
                if isinstance(rows, str):
                    try:
                        rows = json.loads(rows)
                    except json.JSONDecodeError:
                        return []
                return rows if isinstance(rows, list) else []
            else:
                return data

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        if 'result' in data:
            rows = data['result']
            if isinstance(rows, str):
                try:
                    rows = json.loads(rows)
                except json.JSONDecodeError:
                    return []
            return rows if isinstance(rows, list) else []

    return []


def extract_ga_from_text(text):
    """Extract gestational age in weeks from clinical text."""
    ga_weeks = None

    # Pattern: "born at 33 weeks", "born at 33+0 weeks"
    ga_match = re.search(
        r'(?:born\s+(?:\w+\s+)*at\s+|gestational\s+age\s+|GA\s+|gestation[\s:\'\'\']*)[~]?(\d{1,2})(?:\s*\+\s*(\d{1,2}))?\s*weeks?',
        text, re.IGNORECASE
    )
    if ga_match:
        ga_weeks = int(ga_match.group(1))
        ga_days = int(ga_match.group(2)) if ga_match.group(2) else 0
        ga_weeks = ga_weeks + ga_days / 7.0
        return ga_weeks

    # Pattern: "33+0 weeks"
    ga_match2 = re.search(r'(\d{1,2})\s*\+\s*(\d{1,2})\s*weeks?', text)
    if ga_match2:
        ga_weeks = int(ga_match2.group(1)) + int(ga_match2.group(2)) / 7.0
        return ga_weeks

    # Pattern: "premature (33 weeks)", "preterm (33 weeks)"
    ga_match3 = re.search(r'premature\s*\(?(\d{1,2})\s*weeks', text, re.IGNORECASE)
    if ga_match3 is None:
        ga_match3 = re.search(r'preterm\s*\(?(\d{1,2})\s*weeks', text, re.IGNORECASE)
    if ga_match3 is None:
        ga_match3 = re.search(r"(\d{1,2})\s*weeks'?\s*gestation", text, re.IGNORECASE)
    if ga_match3:
        ga_weeks = int(ga_match3.group(1))
        return ga_weeks

    # Pattern: "History of prematurity (33 weeks)"
    ga_match4 = re.search(r'premature\s*\(?(\d{1,2})\s*weeks', text, re.IGNORECASE)
    if ga_match4:
        ga_weeks = int(ga_match4.group(1))
        return ga_weeks

    return ga_weeks


def extract_recumbent_length_from_text(text):
    """Extract recumbent length from clinical text."""
    len_match = re.search(r'[Rr]ecumbent\s+length\s+(\d+\.?\d*)\s*cm', text)
    if len_match:
        return float(len_match.group(1))
    return None


async def main_async(patient_id: str):
    """Main async function to query EHR and calculate percentiles."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Query patient demographics
        patient_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_id, patient_name, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )
        patient_rows = parse_sql_result(patient_result)
        if not patient_rows:
            print(f"No patient found with ID: {patient_id}")
            return

        patient = patient_rows[0]
        sex = patient.get('gender', '').lower()
        birth_date_str = patient.get('birth_date', '')
        birth_date = date.fromisoformat(birth_date_str) if birth_date_str else None

        # Step 1b: Query visit_inpatient for age info (fallback if birth_date missing)
        chrono_age_months = None
        visit_age_is_corrected = False
        visit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_age, patient_age_unit, admission_time, major_diagnosis FROM visit_inpatient WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1"
            }
        )
        visit_rows = parse_sql_result(visit_result)
        visit_admission_time = None
        if visit_rows:
            visit = visit_rows[0]
            age_val = visit.get('patient_age')
            age_unit = visit.get('patient_age_unit', '') or ''
            visit_admission_time = visit.get('admission_time')
            if age_val is not None and not birth_date:
                age_unit_lower = age_unit.lower()
                if 'month' in age_unit_lower:
                    chrono_age_months = float(age_val)
                    if 'corrected' in age_unit_lower:
                        visit_age_is_corrected = True

        # Derive birth_date from admission_time and age if needed
        if not birth_date and chrono_age_months is not None and visit_admission_time:
            adm_date_str = str(visit_admission_time).replace('T', ' ').split('+')[0].split('.')[0]
            adm_date = date.fromisoformat(adm_date_str.split(' ')[0])
            # If age is corrected, we need to add prematurity correction to get chronological age
            # But we don't know prematurity yet, so store as-is and handle later
            birth_date = adm_date - timedelta(days=chrono_age_months * 30.4375)

        print(f"Patient ID: {patient_id}")
        print(f"Sex: {sex}")
        print(f"Birth Date: {birth_date}")
        print()

        # Step 2: Query examination report for EDD, GA, and measurements
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT report_id, exam_findings, intact_exam_report, medical_history FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY exam_time DESC"
            }
        )
        exam_rows = parse_sql_result(exam_result)

        # Extract EDD, GA, and recumbent length from exam reports
        edd = None
        ga_weeks = None
        recumbent_length = None
        all_exam_text = []
        for exam in exam_rows:
            medical_history = exam.get('medical_history', '') or ''
            intact_report = exam.get('intact_exam_report', '') or ''
            exam_findings = exam.get('exam_findings', '') or ''
            combined_text = medical_history + ' ' + intact_report + ' ' + exam_findings
            all_exam_text.append(combined_text)

            # Look for EDD pattern
            if edd is None:
                edd_match = re.search(r'(?:EDD|estimated\s+due\s+date)[\s:]+(\d{4}-\d{2}-\d{2})', combined_text, re.IGNORECASE)
                if edd_match:
                    edd = date.fromisoformat(edd_match.group(1))

            # Extract GA from text
            if ga_weeks is None:
                ga_weeks = extract_ga_from_text(combined_text)

            # Extract recumbent length from exam findings (more precise than vital_signs)
            if recumbent_length is None:
                recumbent_length = extract_recumbent_length_from_text(combined_text)

        # Also check visit_inpatient major_diagnosis for GA info
        if ga_weeks is None and visit_rows:
            major_diag = visit_rows[0].get('major_diagnosis', '') or ''
            ga_weeks = extract_ga_from_text(major_diag)

        # Calculate EDD from GA if not found directly
        if edd is None and ga_weeks is not None and birth_date:
            remaining_weeks = 40 - ga_weeks
            edd = birth_date + timedelta(weeks=remaining_weeks)

        # Step 3: Calculate prematurity correction
        prematurity_days = 0
        if edd and birth_date:
            prematurity_days = (edd - birth_date).days
            if prematurity_days < 0:
                prematurity_days = 0
        elif ga_weeks is not None and ga_weeks < 37:
            # No birth_date/EDD but we have GA - compute prematurity correction directly
            prematurity_days = int((40 - ga_weeks) * 7)

        is_premature = prematurity_days > 0 or (ga_weeks is not None and ga_weeks < 37)
        ga_at_birth = ga_weeks if ga_weeks else (40 - (prematurity_days / 7) if prematurity_days > 0 else 40)

        # If birth_date was derived from a corrected age, adjust it backwards
        # so that chronological age is correctly computed
        if visit_age_is_corrected and birth_date and prematurity_days > 0:
            birth_date = birth_date - timedelta(days=prematurity_days)

        print(f"EDD: {edd}")
        print(f"Prematurity correction: {prematurity_days} days ({prematurity_days/7:.1f} weeks)")
        print(f"Gestational age at birth: ~{ga_at_birth:.0f} weeks")
        print(f"Premature: {'Yes' if is_premature else 'No'}")
        print()

        # Step 4: Query vital signs for height/length measurements
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT vs_id, measure_time, height, weight FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true AND height IS NOT NULL ORDER BY measure_time ASC"
            }
        )
        vitals_rows = parse_sql_result(vitals_result)

        # Step 5: Calculate length-for-age percentiles for each measurement
        print("=" * 70)
        print("Length/Height-for-Age Percentile Results")
        print("=" * 70)

        for vital in vitals_rows:
            measure_time_str = vital.get('measure_time', '')
            height_str = vital.get('height', '')

            if not height_str or not measure_time_str:
                continue

            try:
                height_clean = re.sub(r'[^0-9.]', '', str(height_str).strip())
                height_cm = float(height_clean)
            except (ValueError, TypeError):
                continue

            # Use recumbent length from exam report if available (more precise)
            length_cm = recumbent_length if recumbent_length is not None else height_cm

            # Parse measurement date
            measure_time_str_clean = str(measure_time_str).replace('T', ' ').split('+')[0].split('.')[0]
            measure_date = date.fromisoformat(measure_time_str_clean.split(' ')[0])

            # Calculate chronological age in months
            if birth_date:
                chrono_age_days = (measure_date - birth_date).days
                chrono_age_months_calc = chrono_age_days / 30.4375
            elif chrono_age_months is not None:
                chrono_age_months_calc = chrono_age_months
                chrono_age_days = chrono_age_months * 30.4375
            else:
                print(f"  Cannot calculate age - no birth date or age information available")
                continue

            # Calculate corrected age
            corrected_age_days = max(0, chrono_age_days - prematurity_days) if isinstance(chrono_age_days, (int, float)) else 0
            corrected_age_months = corrected_age_days / 30.4375

            print(f"\nMeasurement Date: {measure_date}")
            print(f"  Recumbent Length: {length_cm} cm")
            if recumbent_length is not None and height_cm != recumbent_length:
                print(f"  Standing Height (vitals): {height_cm} cm")
            print(f"  Chronological Age: {chrono_age_months_calc:.1f} months")

            if is_premature and corrected_age_months < chrono_age_months_calc:
                print(f"  Corrected Age: {corrected_age_months:.1f} months")

            # Determine which age to use for charting
            # Standard practice: correct for prematurity until 24-36 months
            # AAP recommends correction until 24 months; some extend to 36 months for very preterm
            use_corrected_age = is_premature and chrono_age_months_calc < 36
            age_for_chart = corrected_age_months if use_corrected_age else chrono_age_months_calc

            if corrected_age_months <= 36:
                z_score, percentile, (L, M, S) = calculate_percentile(length_cm, age_for_chart, sex)

                age_label = f"Corrected age ({age_for_chart:.1f} mo)" if use_corrected_age else f"Chronological age ({age_for_chart:.1f} mo)"
                print(f"  Chart Used: CDC/NCHS Infant Length-for-Age (<36 months)")
                print(f"  {age_label}")
                print(f"  LMS: L={L:.4f}, M={M:.4f}, S={S:.6f}")
                print(f"  Z-score: {z_score:.2f}")
                print(f"  Percentile: {percentile:.1f}%")

                # Interpretation
                if percentile < 3:
                    print(f"  Interpretation: Below 3rd percentile - may indicate growth faltering; further evaluation recommended")
                elif percentile < 5:
                    print(f"  Interpretation: 3rd-5th percentile - borderline; monitor closely")
                elif percentile <= 85:
                    print(f"  Interpretation: 5th-85th percentile - normal range")
                elif percentile <= 95:
                    print(f"  Interpretation: 85th-95th percentile - above average but within acceptable range")
                else:
                    print(f"  Interpretation: Above 95th percentile - may indicate above-average linear growth")
            else:
                print(f"  Age exceeds 36 months - use CDC Child Height-for-Age (2-20 years) charts")

        # Step 6: If historical infant measurements from exam reports, calculate those too
        print(f"\n{'=' * 70}")
        print("Historical Infant Measurements from Clinical Notes")
        print("=" * 70)

        for combined in all_exam_text:
            hist_pattern = r'At chronological age\s+(\d+)\s+months?\s+\(corrected\s+~?(\d+)\s+months?\):\s+length\s+(\d+\.?\d*)\s+cm'
            matches = re.findall(hist_pattern, combined)

            for match in matches:
                chrono_months = float(match[0])
                corrected_months = float(match[1])
                hist_length_cm = float(match[2])

                z_score, percentile, (L, M, S) = calculate_percentile(hist_length_cm, corrected_months, sex)

                print(f"\nHistorical Measurement (from clinical notes):")
                print(f"  Chronological Age: {chrono_months:.0f} months")
                print(f"  Corrected Age: {corrected_months:.0f} months")
                print(f"  Length: {hist_length_cm} cm")
                print(f"  LMS: L={L:.4f}, M={M:.4f}, S={S:.6f}")
                print(f"  Z-score: {z_score:.2f}")
                print(f"  Percentile: {percentile:.1f}%")

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="CDC/NCHS Infant Length for Age Percentiles Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
