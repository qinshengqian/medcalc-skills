#!/usr/bin/env python3
"""
BMI Calculator (Body Mass Index and BSA)

Calculates BMI, BSA, Ideal Body Weight, Adjusted Body Weight, Lean Body Weight,
and BMI-for-age percentile for pediatric patients (2-20 years) using CDC LMS parameters
from patient height and weight data retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import math
import os
from datetime import datetime, date

from mymcp.manager import MCPManager

# CDC BMI-for-age LMS parameters (selected months, ages 24-240 months)
# Source: CDC Growth Charts, 2000 revised
# Format: {age_in_months: (L, M, S)}
BMI_FOR_AGE_MALE = {
    24: (-0.2485, 16.5515, 0.0978),
    30: (-0.4344, 16.0567, 0.0943),
    36: (-0.5630, 15.6116, 0.0918),
    42: (-0.6618, 15.2597, 0.0900),
    48: (-0.7414, 15.0158, 0.0889),
    54: (-0.8062, 14.8597, 0.0885),
    60: (-0.8570, 14.7907, 0.0886),
    66: (-0.8933, 14.8070, 0.0892),
    72: (-0.9145, 14.9053, 0.0901),
    78: (-0.9205, 15.0811, 0.0913),
    84: (-0.9108, 15.3250, 0.0929),
    90: (-0.8856, 15.6268, 0.0947),
    96: (-0.8462, 15.9735, 0.0967),
    102: (-0.7948, 16.3533, 0.0988),
    108: (-0.7343, 16.7533, 0.1010),
    114: (-0.6682, 17.1627, 0.1032),
    120: (-0.6004, 17.5722, 0.1053),
    126: (-0.5346, 17.9752, 0.1073),
    132: (-0.4739, 18.3668, 0.1091),
    138: (-0.4201, 18.7456, 0.1107),
    144: (-0.3748, 19.1123, 0.1120),
    150: (-0.3384, 19.4684, 0.1132),
    156: (-0.3107, 19.8163, 0.1142),
    162: (-0.2913, 20.1584, 0.1150),
    168: (-0.2795, 20.4969, 0.1157),
    174: (-0.2743, 20.8337, 0.1163),
    180: (-0.2747, 21.1703, 0.1168),
    186: (-0.2797, 21.5077, 0.1173),
    192: (-0.2883, 21.8462, 0.1178),
    198: (-0.2998, 22.1861, 0.1183),
    204: (-0.3134, 22.5278, 0.1188),
    210: (-0.3284, 22.8716, 0.1193),
    216: (-0.3443, 23.2179, 0.1198),
    222: (-0.3607, 23.5672, 0.1204),
    228: (-0.3772, 23.9199, 0.1209),
    234: (-0.3936, 24.2764, 0.1215),
    240: (-0.4097, 24.6370, 0.1221),
}

BMI_FOR_AGE_FEMALE = {
    24: (-0.2485, 16.3684, 0.1003),
    30: (-0.4499, 15.8613, 0.0967),
    36: (-0.5895, 15.4104, 0.0942),
    42: (-0.6968, 15.0590, 0.0924),
    48: (-0.7810, 14.8198, 0.0914),
    54: (-0.8469, 14.6723, 0.0910),
    60: (-0.8957, 14.6164, 0.0912),
    66: (-0.9283, 14.6515, 0.0920),
    72: (-0.9446, 14.7737, 0.0932),
    78: (-0.9444, 14.9773, 0.0948),
    84: (-0.9277, 15.2544, 0.0968),
    90: (-0.8956, 15.5963, 0.0990),
    96: (-0.8499, 15.9922, 0.1014),
    102: (-0.7935, 16.4311, 0.1038),
    108: (-0.7296, 16.8998, 0.1062),
    114: (-0.6622, 17.3850, 0.1085),
    120: (-0.5953, 17.8749, 0.1107),
    126: (-0.5325, 18.3590, 0.1126),
    132: (-0.4765, 18.8301, 0.1143),
    138: (-0.4290, 19.2835, 0.1157),
    144: (-0.3909, 19.7179, 0.1169),
    150: (-0.3624, 20.1346, 0.1179),
    156: (-0.3431, 20.5362, 0.1187),
    162: (-0.3323, 20.9262, 0.1194),
    168: (-0.3290, 21.3083, 0.1200),
    174: (-0.3321, 21.6854, 0.1206),
    180: (-0.3408, 22.0598, 0.1211),
    186: (-0.3541, 22.4334, 0.1217),
    192: (-0.3712, 22.8079, 0.1223),
    198: (-0.3915, 23.1847, 0.1229),
    204: (-0.4142, 23.5650, 0.1236),
    210: (-0.4389, 23.9500, 0.1243),
    216: (-0.4652, 24.3406, 0.1250),
    222: (-0.4927, 24.7379, 0.1257),
    228: (-0.5212, 25.1428, 0.1265),
    234: (-0.5503, 25.5562, 0.1273),
    240: (-0.5799, 25.9789, 0.1281),
}


def interpolate_lms(age_months: float, is_male: bool):
    """Interpolate L, M, S values for a given age in months from CDC reference data."""
    table = BMI_FOR_AGE_MALE if is_male else BMI_FOR_AGE_FEMALE
    ages = sorted(table.keys())

    # Clamp to range
    if age_months <= ages[0]:
        return table[ages[0]]
    if age_months >= ages[-1]:
        return table[ages[-1]]

    # Find bracketing ages
    lower_age = ages[0]
    upper_age = ages[-1]
    for i in range(len(ages) - 1):
        if ages[i] <= age_months <= ages[i + 1]:
            lower_age = ages[i]
            upper_age = ages[i + 1]
            break

    lower_lms = table[lower_age]
    upper_lms = table[upper_age]
    fraction = (age_months - lower_age) / (upper_age - lower_age)

    L = lower_lms[0] + fraction * (upper_lms[0] - lower_lms[0])
    M = lower_lms[1] + fraction * (upper_lms[1] - lower_lms[1])
    S = lower_lms[2] + fraction * (upper_lms[2] - lower_lms[2])

    return (L, M, S)


def norm_cdf(z: float) -> float:
    """Approximate the standard normal CDF using rational approximation."""
    # Abramowitz and Stegun approximation 26.2.17
    a1 = 0.254829592
    a2 = -0.284496736
    a3 = 1.421413741
    a4 = -1.453152027
    a5 = 1.061405429
    p = 0.3275911

    sign = 1 if z >= 0 else -1
    z_abs = abs(z) / math.sqrt(2)
    t = 1.0 / (1.0 + p * z_abs)
    y = 1.0 - (((((a5 * t + a4) * t) + a3) * t + a2) * t + a1) * t * math.exp(-z_abs * z_abs)
    return 0.5 * (1.0 + sign * y)


def calculate_bmi_for_age_percentile(bmi: float, age_months: float, is_male: bool) -> float:
    """
    Calculate BMI-for-age percentile using CDC LMS method.

    LMS method:
    - If L != 0: z = [((BMI/M)^L) - 1] / (L * S)
    - If L == 0: z = ln(BMI/M) / S
    - Percentile = CDF(z) * 100
    """
    L, M, S = interpolate_lms(age_months, is_male)

    if abs(L) < 1e-10:
        z = math.log(bmi / M) / S
    else:
        z = (math.pow(bmi / M, L) - 1) / (L * S)

    percentile = norm_cdf(z) * 100
    return round(percentile, 1)


def classify_bmi_pediatric(percentile: float) -> str:
    """Classify BMI using CDC pediatric weight status categories."""
    if percentile < 5:
        return "Underweight"
    elif percentile < 85:
        return "Healthy weight"
    elif percentile < 95:
        return "Overweight"
    else:
        return "Obese"


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get vital signs (height, weight, measure_time)
    vs_query = f"""
    SELECT patient_id, visit_id, height, weight, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND height IS NOT NULL
      AND weight IS NOT NULL
      AND is_valid = TRUE
    ORDER BY measure_time DESC
    LIMIT 1
    """

    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )

    # Get patient demographics (birth_date, gender)
    pi_query = f"""
    SELECT patient_id, birth_date, gender
    FROM patient_information
    WHERE patient_id = '{patient_id}'
    """

    pi_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": pi_query}
    )

    await manager.cleanup()

    def parse_mcp_result(result):
        """Parse MCP tool result into a list of row dicts."""
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result
        if isinstance(parsed, list):
            row = parsed[0]
            if isinstance(row, dict) and "result" in row:
                return row["result"]
            return parsed
        elif isinstance(parsed, dict) and "result" in parsed:
            return parsed["result"]
        return [parsed]

    # Parse vital signs
    vs_rows = parse_mcp_result(vs_result)
    if not vs_rows:
        raise ValueError(f"No height/weight data found for patient_id: {patient_id}")
    vs_row = vs_rows[0]

    def parse_numeric(value):
        """Extract numeric value from a string that may include units."""
        import re
        match = re.search(r'[\d.]+', str(value))
        if match:
            return float(match.group())
        raise ValueError(f"Cannot parse numeric value from: {value}")

    height = parse_numeric(vs_row["height"])
    weight = parse_numeric(vs_row["weight"])
    measure_time = vs_row.get("measure_time")

    # Parse patient info
    pi_rows = parse_mcp_result(pi_result)
    if not pi_rows:
        raise ValueError(f"No patient info found for patient_id: {patient_id}")
    pi_row = pi_rows[0]

    birth_date = pi_row.get("birth_date")
    gender = pi_row.get("gender", "").strip().lower()
    is_male = gender in ("male", "m", "1")

    # Calculate age in months
    age_months = None
    if birth_date and measure_time:
        if isinstance(birth_date, str):
            birth_date = datetime.strptime(birth_date[:10], "%Y-%m-%d").date()
        if isinstance(measure_time, str):
            # Handle both 'YYYY-MM-DDTHH:MM:SS' and 'YYYY-MM-DD HH:MM:SS' formats
            mt_str = measure_time[:19].replace("T", " ")
            measure_time = datetime.strptime(mt_str, "%Y-%m-%d %H:%M:%S")
        if isinstance(birth_date, date) and isinstance(measure_time, (datetime,)):
            measure_date = measure_time.date()
        elif isinstance(birth_date, date) and isinstance(measure_time, date):
            measure_date = measure_time
        else:
            measure_date = None
        if measure_date:
            delta_days = (measure_date - birth_date).days
            age_months = delta_days / 30.4375  # average days per month

    return {
        "height_cm": height,
        "weight_kg": weight,
        "birth_date": str(birth_date) if birth_date else None,
        "is_male": is_male,
        "age_months": age_months,
        "gender": "Male" if is_male else "Female",
    }


def calculate_bmi(height_cm: float, weight_kg: float) -> float:
    """Calculate Body Mass Index."""
    height_m = height_cm / 100
    return round(weight_kg / (height_m ** 2), 2)


def classify_bmi_adult(bmi: float) -> str:
    """Classify BMI using WHO adult categories."""
    if bmi < 18.5:
        return "Underweight"
    elif bmi < 25:
        return "Normal weight"
    elif bmi < 30:
        return "Overweight"
    elif bmi < 35:
        return "Obesity Class I"
    elif bmi < 40:
        return "Obesity Class II"
    else:
        return "Obesity Class III (Morbid Obesity)"


def calculate_bsa_mosteller(height_cm: float, weight_kg: float) -> float:
    """Calculate Body Surface Area using Mosteller formula."""
    return round(math.sqrt((height_cm * weight_kg) / 3600), 2)


def calculate_bsa_dubois(height_cm: float, weight_kg: float) -> float:
    """Calculate Body Surface Area using Du Bois formula."""
    return round(0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425), 2)


def calculate_ibw_devine(height_cm: float, is_male: bool = True) -> float:
    """Calculate Ideal Body Weight using Devine formula."""
    height_inches = height_cm / 2.54
    if is_male:
        ibw = 50 + 2.3 * (height_inches - 60)
    else:
        ibw = 45.5 + 2.3 * (height_inches - 60)
    return round(ibw, 2)


def calculate_adjusted_bw(ibw: float, actual_weight: float) -> float:
    """Calculate Adjusted Body Weight."""
    return round(ibw + 0.4 * (actual_weight - ibw), 2)


def calculate_lean_bw(ibw: float, actual_weight: float) -> float:
    """Calculate Lean Body Weight."""
    return round(ibw + 0.2 * (actual_weight - ibw), 2)


async def main(patient_id: str, is_male_override: bool = None):
    """Main calculation pipeline."""
    # Step 1: Retrieve patient data from EHR
    data = await get_patient_data(patient_id)
    height_cm = data["height_cm"]
    weight_kg = data["weight_kg"]
    is_male = data["is_male"] if is_male_override is None else is_male_override
    age_months = data["age_months"]

    # Step 2: Perform core calculations
    bmi = calculate_bmi(height_cm, weight_kg)
    bsa_mosteller = calculate_bsa_mosteller(height_cm, weight_kg)
    bsa_dubois = calculate_bsa_dubois(height_cm, weight_kg)
    ibw = calculate_ibw_devine(height_cm, is_male=is_male)
    adj_bw = calculate_adjusted_bw(ibw, weight_kg)
    lean_bw = calculate_lean_bw(ibw, weight_kg)

    # Step 3: Determine BMI classification and percentile
    bmi_for_age_percentile = None
    is_pediatric = age_months is not None and 24 <= age_months <= 240

    if is_pediatric:
        bmi_for_age_percentile = calculate_bmi_for_age_percentile(
            bmi, age_months, is_male
        )
        bmi_class = classify_bmi_pediatric(bmi_for_age_percentile)
    else:
        bmi_class = classify_bmi_adult(bmi)

    # Step 4: Output results
    results = {
        "patient_id": patient_id,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "gender": data["gender"],
        "age_months": round(age_months, 1) if age_months is not None else None,
        "is_pediatric": is_pediatric,
        "bmi": bmi,
        "bmi_classification": bmi_class,
        "bmi_for_age_percentile": bmi_for_age_percentile,
        "bsa_mosteller_m2": bsa_mosteller,
        "bsa_dubois_m2": bsa_dubois,
        "ibw_devine_kg": ibw,
        "adjusted_bw_kg": adj_bw,
        "lean_bw_kg": lean_bw,
    }

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BMI Calculator (Body Mass Index and BSA)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--is_male", action="store_true", default=None, help="Override patient sex to male")
    parser.add_argument("--female", dest="is_male", action="store_false", help="Override patient sex to female")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id, args.is_male))
