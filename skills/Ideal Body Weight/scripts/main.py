import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


def parse_numeric(value, default=0):
    """Parse a numeric value that may include units (e.g., '175 cm', '95 kg')."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    # Remove common unit suffixes and whitespace
    for unit in ['cm', 'kg', 'mmHg', 'mm', 'lb', 'in', 'g']:
        s = s.replace(unit, '').strip()
    try:
        return float(s)
    except (ValueError, TypeError):
        return default


def parse_mcp_result(result) -> list:
    """Parse MCP execution result into a list of dicts."""
    if isinstance(result, str):
        result_str = result.strip()
        try:
            data = json.loads(result_str)
        except json.JSONDecodeError:
            print(f"Failed to parse result as JSON: {result_str[:200]}")
            return []
    else:
        data = result

    rows = []
    if isinstance(data, list) and len(data) > 0:
        first_item = data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            rows = first_item["result"]
        else:
            rows = data
    elif isinstance(data, dict) and "result" in data:
        rows = data["result"]
    else:
        rows = data if isinstance(data, list) else []

    # Filter out non-dict entries
    return [r for r in rows if isinstance(r, dict)]


def is_neonate(patient_age, patient_age_unit):
    """Determine if patient is a neonate (age <= 28 days)."""
    if patient_age is None or not patient_age_unit:
        return False
    age_unit = patient_age_unit.lower().strip()
    try:
        age_val = int(patient_age)
    except (ValueError, TypeError):
        try:
            age_val = float(patient_age)
        except (ValueError, TypeError):
            return False

    if age_unit in ("day", "days", "d"):
        return age_val <= 28
    elif age_unit in ("month", "months", "m"):
        return age_val < 1
    elif age_unit in ("year", "years", "y"):
        return False
    return False


def is_infant(patient_age, patient_age_unit):
    """Determine if patient is an infant (age <= 12 months)."""
    if patient_age is None or not patient_age_unit:
        return False
    age_unit = patient_age_unit.lower().strip()
    try:
        age_val = int(patient_age)
    except (ValueError, TypeError):
        try:
            age_val = float(patient_age)
        except (ValueError, TypeError):
            return False

    if age_unit in ("day", "days", "d"):
        return age_val <= 365
    elif age_unit in ("month", "months", "m"):
        return age_val <= 12
    elif age_unit in ("year", "years", "y"):
        return age_val < 1
    return False


def calculate_ibw_devine(gender, height_cm):
    """
    Calculate IBW using the Devine formula (adults/older children only).
    Males:   IBW (kg) = 50 + 2.3 * (height_inches - 60)
    Females: IBW (kg) = 45.5 + 2.3 * (height_inches - 60)
    """
    height_inches = height_cm / 2.54
    inches_over_5ft = height_inches - 60
    if gender.lower() == "female":
        ibw_kg = 45.5 + 2.3 * inches_over_5ft
    else:
        ibw_kg = 50.0 + 2.3 * inches_over_5ft
    return round(ibw_kg, 2), round(height_inches, 2), round(inches_over_5ft, 2)


async def calculate_ibw(patient_id: str):
    """
    Calculate Ideal Body Weight (IBW) for a given patient.

    For neonates and young infants, IBW formulas are NOT applicable;
    actual body weight should be used for all dosing calculations.

    For adults and older children, the Devine formula is applied.
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient demographics and vital signs (height, weight)
        sql_query = f"""
        SELECT
            pi.patient_id,
            pi.gender,
            pi.birth_date,
            vi.patient_age,
            vi.patient_age_unit,
            vs.height,
            vs.weight,
            vs.measure_time
        FROM patient_information pi
        JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
        LEFT JOIN vital_signs vs ON pi.patient_id = vs.patient_id
        WHERE pi.patient_id = '{patient_id}'
          AND (vs.is_valid IS NULL OR vs.is_valid = true)
        ORDER BY vs.measure_time DESC
        LIMIT 1
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_query}
        )

        rows = parse_mcp_result(result)

        if not rows:
            print(f"No data found for patient_id: {patient_id}")
            return

        row = rows[0]

        # Extract fields
        gender = row.get("gender", "")
        height_cm = parse_numeric(row.get("height", 0))
        actual_weight = parse_numeric(row.get("weight", 0))
        patient_age = row.get("patient_age", None)
        patient_age_unit = row.get("patient_age_unit", "")
        birth_date = row.get("birth_date", None)

        # Determine if neonate
        neonate = is_neonate(patient_age, patient_age_unit)
        infant = is_infant(patient_age, patient_age_unit)

        # Output header
        print("=" * 60)
        print("IDEAL BODY WEIGHT (IBW) CALCULATION")
        print("=" * 60)
        print(f"Patient ID:        {patient_id}")
        print(f"Gender:            {gender}")
        print(f"Age:               {patient_age} {patient_age_unit}")
        print(f"Birth Date:        {birth_date}")
        print(f"Height:            {height_cm} cm")
        print(f"Actual Weight:     {actual_weight} kg")
        print(f"Is Neonate:        {neonate}")
        print("-" * 60)

        if neonate:
            # ========== NEONATE PATH ==========
            # IBW formulas (Devine, Robinson, etc.) are NOT applicable to neonates.
            # Neonatal body composition and pharmacokinetics differ fundamentally
            # from adults. Actual body weight is the standard for all dosing.
            print()
            print("*** NEONATE DETECTED (age <= 28 days) ***")
            print("Adult IBW formulas (Devine, Robinson) are NOT applicable")
            print("to neonates. Neonatal pharmacokinetics scale with actual")
            print("body mass, and no validated IBW formula exists for this age.")
            print()
            print("For neonates, weight-for-gestational-age percentiles (not")
            print("IBW formulas) guide anthropometric assessment.")
            print()
            print(f"Recommended dosing weight: {actual_weight} kg (Actual Body Weight)")
            print()

            # Calculate BMI for reference (though not used for dosing in neonates)
            bmi = None
            if height_cm > 0 and actual_weight > 0:
                height_m = height_cm / 100
                bmi = actual_weight / (height_m ** 2)
                bmi = round(bmi, 1)

            result_data = {
                "patient_id": patient_id,
                "gender": gender,
                "age": f"{patient_age} {patient_age_unit}",
                "birth_date": str(birth_date) if birth_date else None,
                "height_cm": height_cm,
                "actual_weight_kg": actual_weight,
                "bmi": bmi,
                "is_neonate": True,
                "ibw_kg": None,
                "ibw_note": "Not applicable for neonates - adult formulas not validated",
                "recommended_weight_kg": actual_weight,
                "recommended_weight_type": "Actual Body Weight",
                "dosing_recommendation": (
                    "Neonate: Use actual body weight for all medication dosing. "
                    "No IBW formula is validated for neonates. "
                    "For preterm neonates with renal concerns (e.g., elevated cystatin C), "
                    "actual weight still applies but renal dosing adjustments may be needed."
                )
            }

        else:
            # ========== ADULT / OLDER CHILD PATH ==========
            if height_cm == 0 or actual_weight == 0:
                print("ERROR: Missing height or weight data for IBW calculation.")
                return

            ibw_kg, height_inches, inches_over_5ft = calculate_ibw_devine(gender, height_cm)

            # Calculate Adjusted Body Weight
            ajbw_kg = None
            if actual_weight > 0:
                ajbw_kg = ibw_kg + 0.4 * (actual_weight - ibw_kg)
                ajbw_kg = round(ajbw_kg, 2)

            # Calculate BMI for context
            bmi = None
            if height_cm > 0 and actual_weight > 0:
                height_m = height_cm / 100
                bmi = actual_weight / (height_m ** 2)
                bmi = round(bmi, 1)

            # Weight status (adult thresholds)
            weight_status = ""
            if bmi is not None:
                if bmi < 18.5:
                    weight_status = "Underweight"
                elif bmi < 25:
                    weight_status = "Normal weight"
                elif bmi < 30:
                    weight_status = "Overweight"
                else:
                    weight_status = "Obese"

            # Determine dosing weight recommendation
            if actual_weight > 0 and ibw_kg > 0:
                weight_ratio = actual_weight / ibw_kg
                threshold_130 = 1.3 * ibw_kg
                if actual_weight > threshold_130:
                    dosing_recommendation = (
                        f"Patient exceeds 130% of IBW ({round(threshold_130, 2)} kg). "
                        f"Consider using Adjusted Body Weight ({ajbw_kg} kg) for drug dosing."
                    )
                    recommended_weight = ajbw_kg
                    recommended_type = "Adjusted Body Weight"
                elif weight_ratio > 1.2:
                    dosing_recommendation = (
                        "Patient exceeds IBW by >20% but <30%. "
                        "Consider using IBW or AjBW for drug dosing to avoid toxicity."
                    )
                    recommended_weight = ibw_kg
                    recommended_type = "IBW"
                elif weight_ratio < 0.8:
                    dosing_recommendation = "Patient is below IBW by >20%. Use actual body weight for drug dosing."
                    recommended_weight = actual_weight
                    recommended_type = "Actual Body Weight"
                else:
                    dosing_recommendation = "Patient weight is near IBW. Actual body weight is appropriate for drug dosing."
                    recommended_weight = actual_weight
                    recommended_type = "Actual Body Weight"
            else:
                dosing_recommendation = "Insufficient data for dosing recommendation."
                recommended_weight = actual_weight
                recommended_type = "Actual Body Weight"

            print(f"Height (inches):   {height_inches}")
            print(f"Inches over 5ft:   {inches_over_5ft}")
            print(f"IBW (Devine):      {ibw_kg} kg")
            if ajbw_kg is not None:
                print(f"AjBW (40% adjust): {ajbw_kg} kg")
            print(f"BMI:               {bmi} ({weight_status})")
            print(f"Actual/IBW ratio:  {round(actual_weight / ibw_kg, 2)}" if ibw_kg > 0 else "")
            print(f"Dosing Guidance:   {dosing_recommendation}")
            print("=" * 60)

            result_data = {
                "patient_id": patient_id,
                "gender": gender,
                "age": f"{patient_age} {patient_age_unit}",
                "height_cm": height_cm,
                "height_inches": height_inches,
                "inches_over_5ft": inches_over_5ft,
                "actual_weight_kg": actual_weight,
                "ibw_kg": ibw_kg,
                "ajbw_kg": ajbw_kg,
                "bmi": bmi,
                "weight_status": weight_status,
                "is_neonate": False,
                "actual_ibw_ratio": round(actual_weight / ibw_kg, 2) if ibw_kg > 0 else None,
                "recommended_weight_kg": recommended_weight,
                "recommended_weight_type": recommended_type,
                "dosing_recommendation": dosing_recommendation
            }

        print("=" * 60)
        print(f"\nRECOMMENDED DOSING WEIGHT: {result_data['recommended_weight_kg']} kg ({result_data['recommended_weight_type']})")
        print("=" * 60)
        print(f"\nJSON Result: {json.dumps(result_data, indent=2)}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Ideal Body Weight (IBW)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(calculate_ibw(args.patient_id))