#!/usr/bin/env python3
"""
CDC/NCHS Infant Head Circumference for Age Percentiles (<36 months)

Calculates head circumference-for-age percentile for infants under 36 months
using CDC/NCHS 2000 Growth Chart LMS parameters, with support for corrected
age in premature infants.
"""

import argparse
import math
import os
import asyncio
from datetime import date, datetime
from mymcp.manager import MCPManager


# CDC/NCHS 2000 Growth Chart LMS Parameters for Head Circumference-for-Age
# Source: https://www.cdc.gov/growthcharts/data/zscore/hcageinf.xls
# Key: age in months, Value: (L, M, S)

BOYS_LMS = {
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

GIRLS_LMS = {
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


def norm_cdf(x):
    """Standard normal cumulative distribution function."""
    return (1 + math.erf(x / math.sqrt(2))) / 2


def interpolate_lms(age_months, lms_table):
    """
    Interpolate LMS parameters for a given age in months.
    Uses linear interpolation between the two nearest age points.
    """
    ages = sorted(lms_table.keys())

    # Check bounds
    if age_months <= ages[0]:
        return lms_table[ages[0]]
    if age_months >= ages[-1]:
        return lms_table[ages[-1]]

    # Find the two surrounding ages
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
    lower_lms = lms_table[lower_age]
    upper_lms = lms_table[upper_age]
    fraction = (age_months - lower_age) / (upper_age - lower_age)

    L = lower_lms[0] + fraction * (upper_lms[0] - lower_lms[0])
    M = lower_lms[1] + fraction * (upper_lms[1] - lower_lms[1])
    S = lower_lms[2] + fraction * (upper_lms[2] - lower_lms[2])

    return (L, M, S)


def calculate_hc_percentile(sex, age_months, head_circumference_cm):
    """
    Calculate head circumference-for-age z-score and percentile
    using CDC/NCHS 2000 Growth Chart LMS parameters.

    Parameters:
        sex: 'Male' or 'Female'
        age_months: corrected age in months (0-36)
        head_circumference_cm: head circumference in cm

    Returns:
        dict with z_score, percentile, and interpretation
    """
    # Validate age range
    if age_months < 0 or age_months > 36:
        return {
            'error': f'Age {age_months} months is outside the valid range (0-36 months) for this calculator.'
        }

    # Select appropriate LMS table
    if sex.lower() in ['male', 'm', '1']:
        lms_table = BOYS_LMS
    elif sex.lower() in ['female', 'f', '2']:
        lms_table = GIRLS_LMS
    else:
        return {'error': f'Invalid sex: {sex}. Must be Male or Female.'}

    # Get LMS parameters (with interpolation if needed)
    L, M, S = interpolate_lms(age_months, lms_table)

    # Calculate z-score using LMS method
    X = head_circumference_cm
    if L != 0:
        z = ((X / M) ** L - 1) / (L * S)
    else:
        z = math.log(X / M) / S

    # Calculate percentile
    percentile = norm_cdf(z) * 100

    # Interpretation
    if percentile < 3:
        interpretation = 'Microcephaly (below 3rd percentile) - further neurodevelopmental evaluation warranted'
    elif percentile >= 97:
        interpretation = 'Macrocephaly (at or above 97th percentile) - further evaluation warranted'
    else:
        interpretation = 'Normal head circumference (3rd to 97th percentile)'

    return {
        'sex': sex,
        'corrected_age_months': round(age_months, 1),
        'head_circumference_cm': head_circumference_cm,
        'L': round(L, 6),
        'M': round(M, 4),
        'S': round(S, 6),
        'median_hc_cm': round(M, 2),
        'z_score': round(z, 2),
        'percentile': round(percentile, 1),
        'interpretation': interpretation
    }


async def get_patient_data(patient_id):
    """Query the EHR database for patient information."""
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient demographics
        result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
            }
        )

        # Get vital signs (head circumference, measurement date)
        vs_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT * FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 5"
            }
        )

        # Get diagnostic records for prematurity info
        diag_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}'"
            }
        )

        # Get admission record for EDD info
        adm_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT present_illness, past_medical_history, physical_examination FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"
            }
        )

        # Get examination reports for head circumference and EDD
        exam_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT exam_findings, medical_history, exam_time FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY exam_time DESC LIMIT 5"
            }
        )

        # Parse results into usable format
        def parse_sql_result(raw):
            import json
            # Handle various MCP result formats
            if raw is None:
                return []
            # If it's a string, try JSON parse first
            if isinstance(raw, str):
                try:
                    parsed = json.loads(raw)
                    return parse_sql_result(parsed)
                except:
                    return []
            # If it's a dict, check for MCP wrapper format {'sql_id': ..., 'result': [...]}
            if isinstance(raw, dict):
                if 'result' in raw:
                    inner = raw['result']
                    if isinstance(inner, list) and len(inner) > 0:
                        # Check if inner elements are also MCP-wrapped
                        first = inner[0]
                        if isinstance(first, dict) and 'result' in first:
                            # Recursively unwrap
                            all_results = []
                            for item in inner:
                                all_results.extend(parse_sql_result(item))
                            return all_results
                        return inner
                    elif isinstance(inner, str):
                        return parse_sql_result(inner)
                    return []
                # Might be a single record dict
                return [raw]
            # If it's already a list, check if elements need unwrapping
            if isinstance(raw, list):
                if len(raw) > 0:
                    first = raw[0]
                    if isinstance(first, dict) and 'result' in first:
                        all_results = []
                        for item in raw:
                            all_results.extend(parse_sql_result(item))
                        return all_results
                return raw
            return []

        parsed_patient_info = parse_sql_result(result)
        patient_info = parsed_patient_info[0] if parsed_patient_info else None

        parsed_vs = parse_sql_result(vs_result)
        parsed_diag = parse_sql_result(diag_result)
        parsed_adm = parse_sql_result(adm_result)
        parsed_exam = parse_sql_result(exam_result)

        return {
            'patient_info': patient_info,
            'vital_signs': parsed_vs,
            'diagnoses': parsed_diag,
            'admission': parsed_adm,
            'examination_reports': parsed_exam
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='CDC/NCHS Infant Head Circumference for Age Percentiles (<36 months)'
    )
    parser.add_argument('--patient_id', type=str, required=True,
                        help='Patient ID in the EHR system')
    parser.add_argument('--sex', type=str, default=None,
                        help='Sex of the infant (Male/Female). If not provided, will query EHR.')
    parser.add_argument('--age_months', type=float, default=None,
                        help='Corrected age in months. If not provided, will calculate from EHR data.')
    parser.add_argument('--head_circumference_cm', type=float, default=None,
                        help='Head circumference in cm. If not provided, will query EHR.')

    args = parser.parse_args()

    # If all parameters are provided directly, calculate without EHR query
    if args.sex and args.age_months is not None and args.head_circumference_cm is not None:
        result = calculate_hc_percentile(args.sex, args.age_months, args.head_circumference_cm)
    else:
        # Query EHR for patient data
        patient_data = asyncio.run(get_patient_data(args.patient_id))

        # Extract sex from patient_information
        patient_info = patient_data.get('patient_info')
        sex = args.sex
        birth_date = None
        if patient_info:
            if not sex:
                sex = patient_info.get('gender', 'Male')
            birth_date_str = patient_info.get('birth_date')
            if birth_date_str:
                birth_date = datetime.strptime(str(birth_date_str), '%Y-%m-%d').date()

        # Extract head circumference from examination_report
        head_circumference_cm = args.head_circumference_cm
        measurement_date = None
        if not head_circumference_cm:
            # Parse vital signs first
            vs_data = patient_data.get('vital_signs')
            if vs_data and isinstance(vs_data, list) and len(vs_data) > 0:
                vs = vs_data[0]
                hc = vs.get('head_circumference') or vs.get('head_circ')
                if hc:
                    head_circumference_cm = float(hc)
                mt = vs.get('measure_time')
                if mt:
                    try:
                        measurement_date = datetime.strptime(str(mt)[:10], '%Y-%m-%d').date()
                    except:
                        pass

            # If HC not in vital_signs, check examination_report
            if not head_circumference_cm:
                exam_data = patient_data.get('examination_reports')
                if exam_data and isinstance(exam_data, list) and len(exam_data) > 0:
                    try:
                        import re
                        exam = exam_data[0]
                        findings = exam.get('exam_findings', '') or ''
                        # Look for head circumference in exam findings
                        hc_match = re.search(r'head circumference\s+(\d+\.?\d*)\s*cm', findings, re.IGNORECASE)
                        if hc_match:
                            head_circumference_cm = float(hc_match.group(1))
                        # Also check for measurement date
                        et = exam.get('exam_time')
                        if et:
                            try:
                                measurement_date = datetime.strptime(str(et)[:10], '%Y-%m-%d').date()
                            except:
                                pass
                    except Exception:
                        pass

        # Calculate corrected age if not provided
        age_months = args.age_months
        if age_months is None:
            # First, try to parse corrected age directly from medical history
            age_months = None
            exam_data = patient_data.get('examination_reports')
            if exam_data and isinstance(exam_data, list) and len(exam_data) > 0:
                try:
                    import re
                    exam = exam_data[0]
                    mh = exam.get('medical_history', '') or ''
                    # Look for corrected age in medical history
                    ca_match = re.search(r'corrected age\s+(\d+\.?\d*)\s*months?', mh, re.IGNORECASE)
                    if ca_match:
                        age_months = float(ca_match.group(1))
                except Exception:
                    pass

            # If not found in exam data, try admission record
            if age_months is None:
                adm_data = patient_data.get('admission')
                if adm_data and isinstance(adm_data, list) and len(adm_data) > 0:
                    try:
                        import re
                        adm = adm_data[0]
                        pi = adm.get('present_illness', '') or ''
                        ca_match = re.search(r'corrected age\s+(\d+\.?\d*)\s*months?', pi, re.IGNORECASE)
                        if ca_match:
                            age_months = float(ca_match.group(1))
                    except Exception:
                        pass

            # If still not found, calculate from dates
            if age_months is None and birth_date:
                # Determine measurement date
                if not measurement_date:
                    measurement_date = date.today()

                # Calculate chronological age
                chrono_age_days = (measurement_date - birth_date).days
                chrono_age_months = chrono_age_days / 30.4375

                # Look for EDD from multiple sources
                edd = None
                adm_data = patient_data.get('admission')
                if adm_data and isinstance(adm_data, list) and len(adm_data) > 0:
                    try:
                        import re
                        adm = adm_data[0]
                        pi = adm.get('present_illness', '') or ''
                        pmh = adm.get('past_medical_history', '') or ''
                        edd_match = re.search(r'expected due date\s+(\d{4}-\d{2}-\d{2})', pi + ' ' + pmh, re.IGNORECASE)
                        if edd_match:
                            edd = datetime.strptime(edd_match.group(1), '%Y-%m-%d').date()
                    except Exception:
                        pass

                if not edd and exam_data:
                    try:
                        import re
                        exam = exam_data[0]
                        mh = exam.get('medical_history', '') or ''
                        edd_match = re.search(r'expected due date\s+(\d{4}-\d{2}-\d{2})', mh, re.IGNORECASE)
                        if edd_match:
                            edd = datetime.strptime(edd_match.group(1), '%Y-%m-%d').date()
                    except Exception:
                        pass

                if edd:
                    prematurity_days = (edd - birth_date).days
                    # Only apply correction if it's reasonable (prematurity < 40 weeks)
                    if 0 < prematurity_days < 280:
                        corrected_age_months = chrono_age_months - (prematurity_days / 30.4375)
                        age_months = max(0, corrected_age_months)
                    else:
                        age_months = chrono_age_months
                else:
                    age_months = chrono_age_months

        if not sex or age_months is None or head_circumference_cm is None:
            print(f"Error: Could not retrieve all required parameters.")
            print(f"  Sex: {sex}, Age (months): {age_months}, Head Circumference (cm): {head_circumference_cm}")
            return

        result = calculate_hc_percentile(sex, age_months, head_circumference_cm)

    # Output results
    print('=' * 60)
    print('CDC/NCHS Infant Head Circumference for Age Percentiles')
    print('(Birth to 36 months)')
    print('=' * 60)

    if 'error' in result:
        print(f"Error: {result['error']}")
        return

    print(f"Sex:                        {result['sex']}")
    print(f"Corrected Age:              {result['corrected_age_months']} months")
    print(f"Head Circumference:         {result['head_circumference_cm']} cm")
    print(f"---")
    print(f"LMS Parameters:")
    print(f"  L (Box-Cox power):        {result['L']}")
    print(f"  M (Median, cm):           {result['M']}")
    print(f"  S (Coeff. of variation):  {result['S']}")
    print(f"---")
    print(f"Z-Score:                    {result['z_score']}")
    print(f"Percentile:                 {result['percentile']}")
    print(f"---")
    print(f"Interpretation:             {result['interpretation']}")

    # Additional clinical context
    if result['percentile'] < 3:
        print(f"\nClinical Note: Head circumference is below the 3rd percentile for corrected age.")
        print(f"  This indicates microcephaly. Further neurodevelopmental evaluation is warranted.")
        print(f"  Consider imaging studies and genetic evaluation.")
    elif result['percentile'] < 10:
        print(f"\nClinical Note: Head circumference is below the 10th percentile for corrected age.")
        print(f"  While within the normal range, this warrants close monitoring for growth trends.")
        print(f"  Serial measurements are recommended to assess growth velocity.")
    elif result['percentile'] > 97:
        print(f"\nClinical Note: Head circumference is above the 97th percentile for corrected age.")
        print(f"  This indicates macrocephaly. Further evaluation is warranted.")
        print(f"  Consider imaging studies and evaluation for hydrocephalus or other causes.")
    else:
        print(f"\nClinical Note: Head circumference is within the normal range for corrected age.")
        print(f"  Continue routine monitoring at well-child visits.")


if __name__ == '__main__':
    main()
