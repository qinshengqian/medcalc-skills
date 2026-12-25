#!/usr/bin/env python3
"""
CDC/NCHS Infant Weight for Age Percentiles (< 36 months)

Calculates weight-for-age z-score and percentile for infants aged 0 to 36 months
using CDC/NCHS Growth Charts LMS parameters.
Supports corrected age for premature infants.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re
from datetime import datetime, date

from mymcp.manager import MCPManager


# CDC 2000 LMS Parameters for Weight-for-Age, Boys (0-36 months)
# Format: (age_months, L, M, S)
# Source: CDC/NCHS Growth Charts, wtageinf.csv
LMS_BOYS_WFA = [
    (0.0, 1.0531, 3.5303, 0.14610),
    (0.5, 0.9190, 3.9958, 0.13837),
    (1.0, 0.8040, 4.4709, 0.13128),
    (1.5, 0.7052, 4.8966, 0.12538),
    (2.0, 0.6201, 5.2831, 0.12048),
    (2.5, 0.5470, 5.6370, 0.11638),
    (3.0, 0.4841, 5.9644, 0.11286),
    (3.5, 0.4298, 6.2697, 0.10980),
    (4.0, 0.3828, 6.5557, 0.10709),
    (4.5, 0.3421, 6.8247, 0.10467),
    (5.0, 0.3067, 7.0791, 0.10247),
    (5.5, 0.2758, 7.3207, 0.10047),
    (6.0, 0.2488, 7.5510, 0.09862),
    (7.0, 0.2039, 7.9801, 0.09537),
    (8.0, 0.1690, 8.3830, 0.09265),
    (9.0, 0.1418, 8.7638, 0.09031),
    (10.0, 0.1204, 9.1258, 0.08825),
    (11.0, 0.1034, 9.4722, 0.08641),
    (12.0, 0.0897, 9.8055, 0.08474),
    (13.0, 0.0785, 10.1274, 0.08321),
    (14.0, 0.0693, 10.4393, 0.08180),
    (15.0, 0.0615, 10.7424, 0.08049),
    (16.0, 0.0549, 11.0377, 0.07927),
    (17.0, 0.0491, 11.3260, 0.07812),
    (18.0, 0.0440, 11.6081, 0.07704),
    (19.0, 0.0394, 11.8846, 0.07601),
    (20.0, 0.0352, 12.1561, 0.07503),
    (21.0, 0.0314, 12.4232, 0.07410),
    (22.0, 0.0278, 12.6864, 0.07320),
    (23.0, 0.0245, 12.9461, 0.07234),
    (24.0, 0.0213, 13.2028, 0.07151),
    (25.0, 0.0184, 13.4569, 0.07071),
    (26.0, 0.0155, 13.7088, 0.06994),
    (27.0, 0.0128, 13.9590, 0.06920),
    (28.0, 0.0101, 14.2077, 0.06848),
    (29.0, 0.0075, 14.4553, 0.06778),
    (30.0, 0.0050, 14.7021, 0.06711),
    (31.0, 0.0025, 14.9482, 0.06645),
    (32.0, 0.0000, 15.1939, 0.06582),
    (33.0, -0.0025, 15.4393, 0.06520),
    (34.0, -0.0050, 15.6845, 0.06460),
    (35.0, -0.0075, 15.9297, 0.06402),
    (36.0, -0.0100, 16.1750, 0.06345),
]

# CDC 2000 LMS Parameters for Weight-for-Age, Girls (0-36 months)
LMS_GIRLS_WFA = [
    (0.0, 0.9709, 3.4057, 0.14472),
    (0.5, 0.8463, 3.8296, 0.13737),
    (1.0, 0.7393, 4.2885, 0.13079),
    (1.5, 0.6470, 4.7073, 0.12526),
    (2.0, 0.5668, 5.0960, 0.12059),
    (2.5, 0.4969, 5.4597, 0.11657),
    (3.0, 0.4357, 5.8018, 0.11304),
    (3.5, 0.3818, 6.1249, 0.10988),
    (4.0, 0.3341, 6.4312, 0.10702),
    (4.5, 0.2916, 6.7227, 0.10439),
    (5.0, 0.2535, 7.0010, 0.10196),
    (5.5, 0.2191, 7.2674, 0.09969),
    (6.0, 0.1880, 7.5230, 0.09757),
    (7.0, 0.1342, 8.0012, 0.09378),
    (8.0, 0.0900, 8.4523, 0.09071),
    (9.0, 0.0533, 8.8835, 0.08814),
    (10.0, 0.0224, 9.2990, 0.08594),
    (11.0, -0.0037, 9.7018, 0.08401),
    (12.0, -0.0258, 10.0942, 0.08229),
    (13.0, -0.0444, 10.4779, 0.08074),
    (14.0, -0.0601, 10.8543, 0.07933),
    (15.0, -0.0733, 11.2245, 0.07803),
    (16.0, -0.0845, 11.5893, 0.07684),
    (17.0, -0.0939, 11.9496, 0.07573),
    (18.0, -0.1018, 12.3060, 0.07470),
    (19.0, -0.1085, 12.6591, 0.07374),
    (20.0, -0.1141, 13.0094, 0.07284),
    (21.0, -0.1187, 13.3575, 0.07199),
    (22.0, -0.1225, 13.7037, 0.07119),
    (23.0, -0.1255, 14.0485, 0.07043),
    (24.0, -0.1278, 14.3922, 0.06971),
    (25.0, -0.1296, 14.7351, 0.06903),
    (26.0, -0.1308, 15.0775, 0.06838),
    (27.0, -0.1316, 15.4196, 0.06776),
    (28.0, -0.1319, 15.7617, 0.06716),
    (29.0, -0.1318, 16.1040, 0.06659),
    (30.0, -0.1314, 16.4466, 0.06605),
    (31.0, -0.1306, 16.7898, 0.06553),
    (32.0, -0.1295, 17.1336, 0.06502),
    (33.0, -0.1281, 17.4782, 0.06454),
    (34.0, -0.1265, 17.8237, 0.06407),
    (35.0, -0.1246, 18.1702, 0.06362),
    (36.0, -0.1226, 18.5177, 0.06318),
]


def interpolate_lms(age_months, lms_table):
    """Linearly interpolate L, M, S values for a given age in months."""
    ages = [row[0] for row in lms_table]
    if age_months < min(ages) or age_months > max(ages):
        raise ValueError(
            f"Age {age_months} months is out of range "
            f"({min(ages)}-{max(ages)} months) for Weight-for-Age chart"
        )
    for i in range(len(ages) - 1):
        if ages[i] <= age_months <= ages[i + 1]:
            x0, x1 = ages[i], ages[i + 1]
            y0_L, y1_L = lms_table[i][1], lms_table[i + 1][1]
            y0_M, y1_M = lms_table[i][2], lms_table[i + 1][2]
            y0_S, y1_S = lms_table[i][3], lms_table[i + 1][3]
            break
    w = (age_months - x0) / (x1 - x0)
    L = y0_L + w * (y1_L - y0_L)
    M = y0_M + w * (y1_M - y0_M)
    S = y0_S + w * (y1_S - y0_S)
    return L, M, S


def calculate_z_score(weight_kg, L, M, S):
    """Calculate Z-score using LMS method."""
    if abs(L) < 0.001:
        return math.log(weight_kg / M) / S
    else:
        return ((weight_kg / M) ** L - 1) / (L * S)


def z_to_percentile(z):
    """Convert Z-score to percentile using the standard normal CDF (math.erf)."""
    cdf = 0.5 * (1 + math.erf(z / math.sqrt(2)))
    return round(cdf * 100, 2)


def compute_weight_for_age_percentile(sex, age_months, weight_kg):
    """
    Compute weight-for-age Z-score and percentile.

    Args:
        sex: 'Male' or 'Female'
        age_months: age in months (corrected for prematurity)
        weight_kg: weight in kilograms

    Returns:
        dict with z_score and percentile
    """
    lms_table = LMS_BOYS_WFA if sex == 'Male' else LMS_GIRLS_WFA
    L, M, S = interpolate_lms(age_months, lms_table)
    z = calculate_z_score(weight_kg, L, M, S)
    pctl = z_to_percentile(z)
    return {
        "z_score": round(z, 4),
        "percentile": pctl,
        "sex": sex,
        "age_months": round(age_months, 2),
        "weight_kg": weight_kg,
        "L": L,
        "M": M,
        "S": S,
    }


def parse_mcp_result(result):
    """Parse MCP tool execution result into a list of dicts."""
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    if isinstance(result, dict):
        # Could be wrapped in {"result": ...}
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, str):
                try:
                    result = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            else:
                result = inner

    # Handle SQL result format: [{"sql_id": 0, "result": [...]}]
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and "result" in first and "sql_id" in first:
            # Unwrap SQL result format
            all_rows = []
            for item in result:
                inner = item.get("result", [])
                if isinstance(inner, list):
                    all_rows.extend(inner)
            return all_rows

    if isinstance(result, list):
        return result

    return []


def parse_date(d):
    """Parse a date from various formats."""
    if isinstance(d, date) and not isinstance(d, datetime):
        return d
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, str):
        # Handle ISO format with optional time
        d = d.split('T')[0].split(' ')[0]
        return date.fromisoformat(d)
    return date.fromisoformat(str(d).split('T')[0].split(' ')[0])


async def main_async(patient_id):
    """Main async function to query EHR and compute weight-for-age percentile."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT gender, birth_date FROM patient_information WHERE patient_id = '{}'".format(patient_id)
        },
    )
    patient_data = parse_mcp_result(patient_result)
    if not patient_data or len(patient_data) == 0:
        print(f"No patient found with ID: {patient_id}")
        await manager.cleanup()
        return

    gender = patient_data[0]["gender"]
    birth_date_raw = patient_data[0].get("birth_date")

    # Track whether the age we get from visit data is corrected or chronological
    age_is_corrected = False

    # If birth_date is null, try to derive from visit_inpatient
    if birth_date_raw is None or str(birth_date_raw).strip().lower() in ("none", "null", ""):
        vi_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": "SELECT patient_age, patient_age_unit, admission_time FROM visit_inpatient WHERE patient_id = '{}' ORDER BY admission_time DESC LIMIT 1".format(patient_id)
            },
        )
        vi_data = parse_mcp_result(vi_result)
        if vi_data and len(vi_data) > 0:
            age_val = vi_data[0].get("patient_age")
            age_unit = vi_data[0].get("patient_age_unit", "") or ""
            adm_time = parse_date(vi_data[0]["admission_time"])
            if age_val is not None:
                age_val = float(age_val)
                # Check if the stored age is corrected
                if "corrected" in age_unit.lower():
                    age_is_corrected = True
                if "month" in age_unit.lower():
                    birth_date = adm_time - __import__("datetime").timedelta(days=age_val * 30.4375)
                    birth_date = birth_date if isinstance(birth_date, date) else birth_date.date()
                elif "day" in age_unit.lower():
                    birth_date = adm_time - __import__("datetime").timedelta(days=age_val)
                    birth_date = birth_date if isinstance(birth_date, date) else birth_date.date()
                elif "year" in age_unit.lower():
                    birth_date = adm_time - __import__("datetime").timedelta(days=age_val * 365.25)
                    birth_date = birth_date if isinstance(birth_date, date) else birth_date.date()
                else:
                    birth_date = adm_time - __import__("datetime").timedelta(days=age_val * 30.4375)
                    birth_date = birth_date if isinstance(birth_date, date) else birth_date.date()
            else:
                print("Cannot determine birth date from visit data.")
                await manager.cleanup()
                return
        else:
            print("Birth date is null and no visit data found.")
            await manager.cleanup()
            return
    else:
        birth_date = parse_date(birth_date_raw)

    # Map gender
    sex = "Male" if gender in ["Male", "male", "M", "m"] else "Female"

    # Query admission record for EDD / prematurity info and historical growth
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT document_content FROM admission_record WHERE patient_id = '{}' ORDER BY admission_time DESC LIMIT 1".format(patient_id)
        },
    )
    adm_data = parse_mcp_result(adm_result)

    # Determine EDD and prematurity
    edd_date = None
    weeks_premature = 0
    doc_content = ""

    # Collect text from admission_record
    if adm_data and len(adm_data) > 0:
        doc_content = adm_data[0].get("document_content", "") or ""

    # Also search examination_report for EDD/GA info
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT medical_history, exam_findings, intact_exam_report FROM examination_report WHERE patient_id = '{}' ORDER BY report_time DESC LIMIT 1".format(patient_id)
        },
    )
    exam_data = parse_mcp_result(exam_result)
    if exam_data and len(exam_data) > 0:
        for field in ["medical_history", "exam_findings", "intact_exam_report"]:
            val = exam_data[0].get(field, "") or ""
            if val:
                doc_content += " " + val

    # First, look for gestational age at birth (most reliable for prematurity)
    # Patterns with weeks+days format
    ga_patterns_wd = [
        r"(?:preterm|premature)\s+(?:birth|born)\s+at\s+(\d+)\s*\+\s*(\d+)\s*weeks?",
        r"born\s+at\s+(\d+)\s*\+\s*(\d+)\s*weeks?",
        r"(\d+)\s*\+\s*(\d+)\s*weeks?[''\s]*(?:gestation|GA)",
    ]
    # Patterns with weeks only (no days)
    ga_patterns_w = [
        r"(?:preterm|premature)\s+(?:birth|born)\s+at\s+(\d+)\s*weeks?",
        r"born\s+at\s+(\d+)\s*weeks?",
        r"(\d+)\s*weeks?[''\s]*(?:gestation|GA)",
    ]
    ga_found = False
    for pat in ga_patterns_wd:
        ga_match = re.search(pat, doc_content, re.IGNORECASE)
        if ga_match:
            ga_weeks = int(ga_match.group(1))
            ga_days = int(ga_match.group(2))
            if 20 <= ga_weeks <= 42:
                weeks_premature = 40 - (ga_weeks + ga_days / 7.0)
                ga_found = True
                break
    if not ga_found:
        for pat in ga_patterns_w:
            ga_match = re.search(pat, doc_content, re.IGNORECASE)
            if ga_match:
                ga_weeks = int(ga_match.group(1))
                ga_days = 0
                if 20 <= ga_weeks <= 42:
                    weeks_premature = 40 - ga_weeks
                    ga_found = True
                    break

    if not ga_found:
        # Fall back to EDD pattern
        edd_patterns = [
            r"EDD\s*[:\s]*\s*(\d{4}-\d{2}-\d{2})",
            r"expected\s+due\s+date\s+(\d{4}-\d{2}-\d{2})",
            r"due\s+date\s+(\d{4}-\d{2}-\d{2})",
        ]
        for pat in edd_patterns:
            edd_match = re.search(pat, doc_content, re.IGNORECASE)
            if edd_match:
                edd_date = parse_date(edd_match.group(1))
                calc_weeks = (edd_date - birth_date).days / 7.0
                # Sanity check: weeks_premature should be between 0 and 20
                if 0 <= calc_weeks <= 20:
                    weeks_premature = calc_weeks
                    break
                else:
                    edd_date = None  # Reset, EDD doesn't make sense with recorded birth_date

    is_premature = weeks_premature >= 2

    # Collect all weight measurements to evaluate
    measurements = []

    # 1. Parse historical growth data from admission_record document_content
    # Pattern: "At chronological age X months (corrected ~Y months): length Z cm; weight W kg"
    growth_matches = re.finditer(
        r"At chronological age\s+(\d+)\s+months?\s*\(corrected\s+~?(\d+)\s+months?\).*?weight\s+([\d.]+)\s*kg",
        doc_content,
        re.IGNORECASE | re.DOTALL,
    )
    for gm in growth_matches:
        chrono_age_m = int(gm.group(1))
        corrected_age_m = int(gm.group(2))
        wt = float(gm.group(3))
        measurements.append({
            'label': 'Historical Infant Visit',
            'weight_kg': wt,
            'chrono_months': float(chrono_age_m),
            'corrected_months': float(corrected_age_m),
        })

    # 2. Get vital signs data
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT height, weight, measure_time FROM vital_signs WHERE patient_id = '{}' AND weight IS NOT NULL ORDER BY measure_time ASC".format(patient_id)
        },
    )
    vs_data = parse_mcp_result(vs_result)

    for vs in vs_data:
        wt_str = str(vs['weight'])
        # Strip non-numeric suffixes like 'kg'
        wt_match = re.match(r'([\d.]+)', wt_str)
        if not wt_match:
            continue
        wt = float(wt_match.group(1))
        mt = parse_date(vs['measure_time'])
        chrono_days = (mt - birth_date).days
        chrono_months = chrono_days / 30.4375
        if age_is_corrected:
            # birth_date was derived from corrected age, so chrono_months
            # is actually the corrected age; true chronological age is higher
            corrected_months = chrono_months
            chrono_months = chrono_months + (weeks_premature / 4.345)
        else:
            corrected_months = chrono_months
            if is_premature:
                corrected_months = chrono_months - (weeks_premature / 4.345)
        measurements.append({
            'label': 'Vital Signs Visit ({})'.format(mt),
            'weight_kg': wt,
            'chrono_months': round(chrono_months, 2),
            'corrected_months': round(corrected_months, 2),
        })

    await manager.cleanup()

    if not measurements:
        print("No weight measurements found for this patient.")
        return

    # Print header
    print("=" * 60)
    print("CDC/NCHS Infant Weight for Age Percentiles (< 36 months)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Sex: {sex}")
    print(f"Birth Date: {birth_date}")
    if is_premature:
        if edd_date:
            print(f"EDD: {edd_date}")
        print(f"Weeks Premature: {weeks_premature:.1f} weeks")
        print(f"Premature: Yes")
    print()

    # Process each measurement
    # Clinical practice varies on age correction cutoff for weight:
    # - AAP suggests correcting until 24-36 months for growth parameters
    # - Many clinicians correct until 36 months, especially for moderate-late preterm
    # - For this calculator, we use corrected age throughout the 0-36 month range
    #   since the infant charts are specifically designed for this age group
    for m in measurements:
        if is_premature:
            age_to_use = m['corrected_months']
            age_label = "Corrected Age"
        else:
            age_to_use = m['chrono_months']
            age_label = "Chronological Age"

        print(f"--- {m['label']} ---")
        print(f"  Chronological Age: {m['chrono_months']:.2f} months")
        if is_premature:
            print(f"  Corrected Age: {m['corrected_months']:.2f} months")
        print(f"  Age Used for Chart: {age_label} = {age_to_use:.2f} months")
        print(f"  Weight: {m['weight_kg']:.2f} kg")

        # Validate age range for infant chart
        if age_to_use < 0:
            print(f"  Warning: Corrected age is negative ({age_to_use:.2f} months). Cannot compute percentile.")
            print()
            continue

        if age_to_use > 36:
            print(f"  Note: Age ({age_to_use:.2f} months) exceeds the 36-month limit for infant charts.")
            print(f"  Consider using the 2-20 year weight-for-age chart instead.")
            print()
            continue

        # Compute percentile
        try:
            result = compute_weight_for_age_percentile(sex, age_to_use, m['weight_kg'])
        except ValueError as e:
            print(f"  Error: {e}")
            print()
            continue

        print(f"  LMS Parameters at {age_to_use:.2f} months:")
        print(f"    L (Box-Cox) = {result['L']:.9f}")
        print(f"    M (Median)  = {result['M']:.4f} kg")
        print(f"    S (CV)      = {result['S']:.9f}")
        print(f"  Results:")
        print(f"    Z-score:    {result['z_score']:.4f}")
        print(f"    Percentile: {result['percentile']:.2f}%")

        # Interpretation
        pctl = result['percentile']
        if pctl < 3:
            interp = "Below 3rd percentile - Possible underweight/failure to thrive; warrants further evaluation"
        elif pctl < 5:
            interp = "3rd-5th percentile - Borderline low; close monitoring recommended"
        elif pctl <= 85:
            interp = "5th-85th percentile - Normal weight-for-age range"
        elif pctl <= 95:
            interp = "85th-95th percentile - Above average; nutritional counseling may be beneficial"
        else:
            interp = "Above 95th percentile - High weight; further evaluation recommended"

        print(f"  Interpretation: {interp}")
        print(f"  Median weight at this age: {result['M']:.2f} kg")
        print(f"  Difference from median: {m['weight_kg'] - result['M']:.2f} kg")
        print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="CDC/NCHS Infant Weight for Age Percentiles (< 36 months)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))