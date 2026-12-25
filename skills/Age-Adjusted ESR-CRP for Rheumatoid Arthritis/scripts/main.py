#!/usr/bin/env python3
"""
Age-Adjusted ESR/CRP Assessment for Rheumatoid Arthritis

Determines which inflammatory marker (ESR or CRP) is more reliable for
RA disease activity assessment by adjusting ESR for age and sex.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient demographics and lab results from the EHR database."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient age and sex from visit_inpatient
    age_sex_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, patient_age, patient_age_unit
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1;
            """
        }
    )

    def parse_sql_result(raw_result):
        """Parse the MCP SQL result format into a list of row dicts."""
        data = json.loads(raw_result)
        if isinstance(data, list) and len(data) > 0:
            first = data[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
            return data
        if isinstance(data, dict) and "result" in data:
            return data["result"]
        return []

    age_sex_rows = parse_sql_result(age_sex_result)
    if not age_sex_rows:
        await manager.cleanup()
        raise ValueError(f"No patient demographics found for patient_id: {patient_id}")

    patient_info = age_sex_rows[0]
    age = patient_info.get("patient_age")
    sex = patient_info.get("gender", "").strip()

    if age is None:
        # Fallback: try patient_information table
        birth_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, gender, birth_date,
                       EXTRACT(YEAR FROM age(CURRENT_DATE, birth_date)) as calc_age
                FROM patient_information
                WHERE patient_id = '{patient_id}'
                LIMIT 1;
                """
            }
        )
        birth_rows = parse_sql_result(birth_result)
        if birth_rows:
            age = birth_rows[0].get("calc_age")
            if sex is None:
                sex = birth_rows[0].get("gender", "").strip()

    # Query ESR and CRP lab results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%ESR%'
                 OR test_item_name ILIKE '%erythrocyte sedimentation%'
                 OR test_item_name ILIKE '%C-reactive protein%'
                 OR test_item_name ILIKE '%CRP%'
                 OR test_item_name ILIKE '%hsCRP%'
                 OR test_item_name ILIKE '%hs-CRP%')
            ORDER BY report_time DESC
            LIMIT 20;
            """
        }
    )

    lab_rows = parse_sql_result(lab_result)

    esr_value = None
    crp_value = None
    esr_unit = None
    crp_unit = None

    if lab_rows:
        for row in lab_rows:
            item_name = row.get("test_item_name", "").lower()
            test_result = row.get("test_result")
            unit = row.get("unit", "")

            try:
                result_float = float(test_result)
            except (ValueError, TypeError):
                continue

            if "erythrocyte sedimentation" in item_name or "esr" in item_name:
                if esr_value is None:
                    esr_value = result_float
                    esr_unit = unit
            elif "c-reactive" in item_name or "crp" in item_name or "hscrp" in item_name:
                if crp_value is None:
                    crp_value = result_float
                    crp_unit = unit

    await manager.cleanup()

    return {
        "age": age,
        "sex": sex,
        "esr_value": esr_value,
        "esr_unit": esr_unit,
        "crp_value": crp_value,
        "crp_unit": crp_unit,
    }


def calculate_age_adjusted_esr(age: int, sex: str) -> dict:
    """
    Calculate the age-adjusted upper limit of normal for ESR.

    Formula (Miller et al., BMJ 1983):
    - Males:   Age / 2 mm/hr
    - Females: (Age + 10) / 2 mm/hr
    """
    sex_normalized = sex.strip().lower()

    if sex_normalized in ["female", "f", "女"]:
        age_adjusted_upper = (age + 10) / 2.0
        standard_upper = 20.0  # Standard ULN for females
        sex_label = "Female"
    elif sex_normalized in ["male", "m", "男"]:
        age_adjusted_upper = age / 2.0
        standard_upper = 15.0  # Standard ULN for males
        sex_label = "Male"
    else:
        # Default to female formula as more conservative (higher ULN)
        age_adjusted_upper = (age + 10) / 2.0
        standard_upper = 20.0
        sex_label = sex

    return {
        "sex_label": sex_label,
        "standard_upper": standard_upper,
        "age_adjusted_upper": age_adjusted_upper,
    }


def assess_markers(esr_value: float, crp_value: float, age: int, sex: str) -> dict:
    """
    Assess ESR and CRP, determine recommended marker for disease activity scoring.
    """
    esr_ref = calculate_age_adjusted_esr(age, sex)

    # CRP upper limit (standard, not age-dependent)
    crp_upper_limit = 10.0  # mg/L for standard CRP; 5.0 for hs-CRP

    # Determine elevation status
    esr_elevated_standard = esr_value > esr_ref["standard_upper"] if esr_value is not None else None
    esr_elevated_age_adjusted = esr_value > esr_ref["age_adjusted_upper"] if esr_value is not None else None
    crp_elevated = crp_value > crp_upper_limit if crp_value is not None else None

    # Determine recommended marker
    recommended_marker = ""
    interpretation = ""

    if esr_value is not None and crp_value is not None:
        if esr_elevated_standard and not esr_elevated_age_adjusted:
            # ESR appears elevated by standard but not by age-adjusted
            if crp_elevated:
                recommended_marker = "CRP"
                interpretation = (
                    f"ESR of {esr_value} mm/hr exceeds the standard upper limit of "
                    f"{esr_ref['standard_upper']:.0f} mm/hr for {esr_ref['sex_label']}s, "
                    f"but is WITHIN the age-adjusted upper limit of "
                    f"{esr_ref['age_adjusted_upper']:.0f} mm/hr (age {age}, {esr_ref['sex_label']}). "
                    f"This suggests the ESR elevation is age-related rather than truly inflammatory. "
                    f"CRP is elevated at {crp_value} mg/L and is the preferred marker for "
                    f"disease activity scoring, as it is not affected by age or sex. "
                    f"Use CRP-based disease activity indices (e.g., DAS28-CRP)."
                )
            else:
                recommended_marker = "CRP"
                interpretation = (
                    f"ESR of {esr_value} mm/hr exceeds the standard upper limit of "
                    f"{esr_ref['standard_upper']:.0f} mm/hr for {esr_ref['sex_label']}s, "
                    f"but is WITHIN the age-adjusted upper limit of "
                    f"{esr_ref['age_adjusted_upper']:.0f} mm/hr (age {age}, {esr_ref['sex_label']}). "
                    f"This suggests the apparent ESR elevation is likely age-related rather than "
                    f"reflecting true inflammation. CRP is {crp_value} mg/L (within normal limits). "
                    f"CRP is the preferred marker for disease activity scoring as it avoids "
                    f"age-related overestimation of inflammation. Use CRP-based disease activity "
                    f"indices (e.g., DAS28-CRP)."
                )
        elif esr_elevated_age_adjusted:
            if crp_elevated:
                recommended_marker = "Either"
                interpretation = (
                    f"ESR of {esr_value} mm/hr exceeds BOTH the standard upper limit "
                    f"({esr_ref['standard_upper']:.0f} mm/hr) and the age-adjusted upper limit "
                    f"({esr_ref['age_adjusted_upper']:.0f} mm/hr) for a {age}-year-old "
                    f"{esr_ref['sex_label']}. CRP is also elevated at {crp_value} mg/L. "
                    f"Both markers are concordant and indicate active inflammation. "
                    f"Either ESR-based or CRP-based disease activity scores may be used "
                    f"(e.g., DAS28-ESR or DAS28-CRP)."
                )
            else:
                recommended_marker = "ESR (with age-adjusted interpretation)"
                interpretation = (
                    f"ESR of {esr_value} mm/hr exceeds even the age-adjusted upper limit of "
                    f"{esr_ref['age_adjusted_upper']:.0f} mm/hr for a {age}-year-old "
                    f"{esr_ref['sex_label']}, suggesting true inflammatory elevation beyond "
                    f"age effects. CRP is within normal limits at {crp_value} mg/L. "
                    f"This discordance may occur in certain RA presentations. ESR-based "
                    f"disease activity scores are valid but should be interpreted with "
                    f"awareness of the age-adjusted baseline."
                )
        else:
            # ESR not elevated even by standard
            if crp_elevated:
                recommended_marker = "CRP"
                interpretation = (
                    f"ESR of {esr_value} mm/hr is within both standard ({esr_ref['standard_upper']:.0f} mm/hr) "
                    f"and age-adjusted ({esr_ref['age_adjusted_upper']:.0f} mm/hr) limits for a "
                    f"{age}-year-old {esr_ref['sex_label']}. CRP is elevated at {crp_value} mg/L. "
                    f"CRP is the preferred marker as it more sensitively reflects the "
                    f"inflammatory state. Use CRP-based disease activity indices "
                    f"(e.g., DAS28-CRP)."
                )
            else:
                recommended_marker = "Either (both normal)"
                interpretation = (
                    f"Both ESR ({esr_value} mm/hr) and CRP ({crp_value} mg/L) are within "
                    f"normal limits. ESR is well below both the standard "
                    f"({esr_ref['standard_upper']:.0f} mm/hr) and age-adjusted "
                    f"({esr_ref['age_adjusted_upper']:.0f} mm/hr) upper limits for a "
                    f"{age}-year-old {esr_ref['sex_label']}. This may suggest low "
                    f"inflammatory burden, but clinical correlation is needed as "
                    f"serologic markers do not always reflect disease activity."
                )

    return {
        "age": age,
        "sex": esr_ref["sex_label"],
        "esr_value": esr_value,
        "crp_value": crp_value,
        "esr_upper_limit_standard": esr_ref["standard_upper"],
        "esr_upper_limit_age_adjusted": esr_ref["age_adjusted_upper"],
        "crp_upper_limit": crp_upper_limit,
        "esr_elevated_standard": esr_elevated_standard,
        "esr_elevated_age_adjusted": esr_elevated_age_adjusted,
        "crp_elevated": crp_elevated,
        "recommended_marker": recommended_marker,
        "interpretation": interpretation,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Age-Adjusted ESR/CRP Assessment for Rheumatoid Arthritis"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient identifier for EHR data retrieval"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Retrieve patient data from EHR
    data = await get_patient_data(patient_id)

    age = data["age"]
    sex = data["sex"]
    esr_value = data["esr_value"]
    crp_value = data["crp_value"]

    if age is None:
        print(json.dumps({"error": f"Unable to determine age for patient {patient_id}"}, indent=2))
        sys.exit(1)

    if esr_value is None and crp_value is None:
        print(json.dumps({"error": f"No ESR or CRP values found for patient {patient_id}"}, indent=2))
        sys.exit(1)

    # Perform assessment
    results = assess_markers(esr_value, crp_value, int(age), sex)

    # Output results
    print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
