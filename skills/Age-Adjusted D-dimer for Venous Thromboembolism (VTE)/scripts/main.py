#!/usr/bin/env python3
"""
Age-Adjusted D-dimer for Venous Thromboembolism (VTE) Calculator

Determines the age-adjusted D-dimer threshold for VTE exclusion.
For patients aged 50 and older, the threshold is age × 10 µg/L FEU.
For patients under 50, the standard threshold of 500 µg/L FEU applies.

Reference:
- Righini M, et al. JAMA. 2014;311(11):1117-1124 (ADJUST-PE study)
- Douma RA, et al. Haematologica. 2012;97(10):1507-1513
"""

import os
import json
import argparse
import asyncio
from datetime import datetime
from mymcp.manager import MCPManager


def convert_to_ugl(value: float, from_unit: str) -> float:
    """Convert D-dimer value to µg/L FEU based on the source unit."""
    unit_lower = from_unit.lower().strip()

    # Determine mass unit multiplier
    if "mg" in unit_lower:
        mass_multiplier = 1000.0  # mg -> µg
    else:
        mass_multiplier = 1.0  # already µg

    # Determine volume unit multiplier
    if "ml" in unit_lower:
        volume_multiplier = 1000.0  # per mL -> per L
    else:
        volume_multiplier = 1.0  # already per L

    return value * mass_multiplier * volume_multiplier


def detect_unit(d_dimer_value: float, d_dimer_unit: str, standard_high: float) -> str:
    """
    Robustly detect whether D-dimer is in mg/L FEU, µg/L FEU, mg/mL FEU, or µg/mL FEU.
    Uses both the unit string and the magnitude of values to infer the unit.
    """
    unit_lower = d_dimer_unit.lower().strip()

    # Check for explicit mass and volume unit combinations
    has_mg = "mg" in unit_lower
    has_ug = "µg" in unit_lower or "ug" in unit_lower
    has_ml = "ml" in unit_lower
    has_per_l = "/l" in unit_lower or "per l" in unit_lower

    # Specific unit detection
    if has_mg and has_ml:
        return "mg/mL FEU"
    elif has_mg and (has_per_l or not has_ml):
        return "mg/L FEU"
    elif has_ug and has_ml:
        return "µg/mL FEU"
    elif has_ug and (has_per_l or not has_ml):
        return "µg/L FEU"

    # Fallback: infer from value magnitude
    # Typical D-dimer in mg/L or µg/mL: 0.1 - 5.0; in µg/L: 100 - 5000
    # If both d_dimer_value and standard_high are small (< 50), likely mg/L or µg/mL
    if d_dimer_value < 50 and standard_high < 50:
        return "µg/mL FEU"

    return "µg/L FEU"


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient age and D-dimer results from the EHR."""

    # Query patient age from visit_inpatient
    age_query = f"""
    SELECT patient_id, patient_age, patient_age_unit, admission_time
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1;
    """

    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": age_query}
    )

    age_data = json.loads(age_result)
    if not age_data or not age_data[0].get("result"):
        raise ValueError(f"No age data found for patient {patient_id}")

    age_records = age_data[0]["result"]
    patient_age = age_records[0]["patient_age"]
    patient_age_unit = age_records[0].get("patient_age_unit", "years")

    # Query D-dimer from laboratory_result
    d_dimer_query = f"""
    SELECT patient_id, visit_id, test_item_name, test_result, unit,
           normal_low, normal_high, reference_range, abnormal_flag, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (test_item_name ILIKE '%d-dimer%' OR test_item_name ILIKE '%d dimer%'
           OR test_item_name ILIKE '%ddimer%' OR test_item_name ILIKE '%D二聚体%')
    ORDER BY report_id DESC
    LIMIT 1;
    """

    d_dimer_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": d_dimer_query}
    )

    d_dimer_data = json.loads(d_dimer_result)
    if not d_dimer_data or not d_dimer_data[0].get("result"):
        raise ValueError(f"No D-dimer data found for patient {patient_id}")

    d_dimer_records = d_dimer_data[0]["result"]
    d_dimer_record = d_dimer_records[0]

    return {
        "patient_age": patient_age,
        "patient_age_unit": patient_age_unit,
        "d_dimer_value": float(d_dimer_record["test_result"]),
        "d_dimer_unit": d_dimer_record["unit"],
        "d_dimer_report_time": str(d_dimer_record["report_time"]),
        "standard_high": float(d_dimer_record.get("normal_high", 0.49)),
    }


def calculate_age_adjusted_d_dimer(patient_age: int, d_dimer_value: float,
                                     standard_threshold: float = 500.0,
                                     d_dimer_unit: str = "µg/L FEU") -> dict:
    """
    Calculate the age-adjusted D-dimer threshold and interpret the result.

    For age >= 50: age_adjusted_threshold = age × 10 µg/L FEU
    For age < 50: age_adjusted_threshold = 500 µg/L FEU (standard)

    All internal calculations use µg/L FEU. If input is in mg/L FEU,
    values are converted by multiplying by 1000.
    """
    # Normalize units to µg/L FEU using robust detection
    input_unit = detect_unit(d_dimer_value, d_dimer_unit, standard_threshold)
    if input_unit == "µg/L FEU":
        d_dimer_value_ugl = d_dimer_value
        standard_threshold_ugl = standard_threshold
    else:
        d_dimer_value_ugl = convert_to_ugl(d_dimer_value, input_unit)
        standard_threshold_ugl = convert_to_ugl(standard_threshold, input_unit)

    # Calculate age-adjusted threshold (always in µg/L FEU)
    if patient_age >= 50:
        age_adjusted_threshold = patient_age * 10
    else:
        age_adjusted_threshold = 500

    # Compare to thresholds (all in µg/L FEU)
    above_standard = d_dimer_value_ugl > standard_threshold_ugl
    above_age_adjusted = d_dimer_value_ugl > age_adjusted_threshold

    # Format display values
    if input_unit == "µg/L FEU":
        d_dimer_display = f"{d_dimer_value:.0f} µg/L FEU"
        standard_display = f"{standard_threshold:.0f} µg/L FEU"
    else:
        d_dimer_display = f"{d_dimer_value} {input_unit} ({d_dimer_value_ugl:.0f} µg/L FEU)"
        standard_display = f"{standard_threshold} {input_unit} ({standard_threshold_ugl:.0f} µg/L FEU)"

    # Interpretation
    if not above_age_adjusted:
        interpretation = (
            f"D-dimer ({d_dimer_display}) is BELOW the age-adjusted threshold "
            f"({age_adjusted_threshold} µg/L FEU for age {patient_age}). "
            f"In a patient with low or moderate pre-test probability, VTE can be safely "
            f"ruled out without further imaging (negative predictive value >99%)."
        )
    else:
        if above_standard and patient_age >= 50:
            interpretation = (
                f"D-dimer ({d_dimer_display}) is ABOVE BOTH the standard threshold "
                f"({standard_display}) and the age-adjusted threshold "
                f"({age_adjusted_threshold} µg/L FEU for age {patient_age}). "
                f"This is a concerning elevation that warrants urgent diagnostic imaging "
                f"(e.g., CTPA for PE, compression ultrasonography for DVT) to evaluate for VTE."
            )
        else:
            interpretation = (
                f"D-dimer ({d_dimer_display}) is above the age-adjusted threshold "
                f"({age_adjusted_threshold} µg/L FEU for age {patient_age}). "
                f"Further diagnostic imaging (e.g., CTPA, compression ultrasonography) is "
                f"recommended to evaluate for VTE."
            )

    # Additional clinical context
    if above_age_adjusted and patient_age >= 50:
        clinical_note = (
            f"Note: While age-adjusted thresholds improve specificity in older patients, "
            f"this patient's D-dimer exceeds the age-adjusted cutoff. "
            f"The clinical presentation should guide the urgency and type of diagnostic workup. "
            f"In high pre-test probability scenarios, imaging should proceed regardless of D-dimer."
        )
    else:
        clinical_note = ""

    return {
        "patient_age": patient_age,
        "d_dimer_value": d_dimer_value,
        "d_dimer_unit": d_dimer_unit,
        "d_dimer_value_ugl": d_dimer_value_ugl,
        "standard_threshold": standard_threshold,
        "standard_threshold_ugl": standard_threshold_ugl,
        "age_adjusted_threshold": age_adjusted_threshold,
        "above_standard_threshold": above_standard,
        "above_age_adjusted_threshold": above_age_adjusted,
        "interpretation": interpretation,
        "clinical_note": clinical_note,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Age-Adjusted D-dimer for VTE Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(patient_id, manager)

        # Calculate age-adjusted D-dimer
        result = calculate_age_adjusted_d_dimer(
            patient_age=data["patient_age"],
            d_dimer_value=data["d_dimer_value"],
            standard_threshold=data.get("standard_high", 500.0) or 500.0,
            d_dimer_unit=data.get("d_dimer_unit", "µg/L FEU"),
        )

        # Print results
        print("=" * 70)
        print("AGE-ADJUSTED D-DIMER FOR VENOUS THROMBOEMBOLISM (VTE)")
        print("=" * 70)
        print(f"Patient ID:           {patient_id}")
        print(f"Patient Age:          {result['patient_age']} years")
        print(f"D-dimer Value:        {result['d_dimer_value']} {result['d_dimer_unit']} = {result['d_dimer_value_ugl']:.0f} µg/L FEU")
        print(f"Standard Threshold:   {result['standard_threshold']} {result['d_dimer_unit']} = {result['standard_threshold_ugl']:.0f} µg/L FEU")
        print(f"Age-Adjusted Cutoff:  {result['age_adjusted_threshold']} µg/L FEU (age {result['patient_age']} × 10)")
        print("-" * 70)
        print(f"Above Standard Threshold:    {'Yes' if result['above_standard_threshold'] else 'No'}")
        print(f"Above Age-Adjusted Threshold: {'Yes' if result['above_age_adjusted_threshold'] else 'No'}")
        print("-" * 70)
        print(f"\nInterpretation:")
        print(f"{result['interpretation']}")
        if result['clinical_note']:
            print(f"\n{result['clinical_note']}")
        print("=" * 70)

        # Also output JSON for programmatic use
        print("\nJSON_OUTPUT:")
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
