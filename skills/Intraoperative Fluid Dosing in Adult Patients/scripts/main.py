#!/usr/bin/env python3
"""
Intraoperative Fluid Dosing in Adult Patients

Calculates base hourly fluid requirement, NPO fluid deficit, and intraoperative
fluid dosing based on surgical severity for adult patients weighing >=20 kg.

Supports both actual body weight and Ideal Body Weight (IBW) using the Devine formula.
In obese patients or those with significant fluid shifts, IBW is recommended to avoid
overestimation of fluid needs and dilutional coagulopathy.

Based on the 4-2-1 rule (Holliday-Segar) and MDCalc methodology.
"""

import argparse
import asyncio
import json
import math
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP result which can come in various nested formats."""
    def unwrap(data):
        """Recursively unwrap nested result structures."""
        # String: try JSON parse first
        if isinstance(data, str):
            try:
                return unwrap(json.loads(data))
            except (json.JSONDecodeError, TypeError):
                return []
        # List: check if items have sql_id/result structure
        if isinstance(data, list):
            if len(data) > 0 and isinstance(data[0], dict) and "sql_id" in data[0] and "result" in data[0]:
                all_rows = []
                for item in data:
                    inner = item.get("result", [])
                    if isinstance(inner, list):
                        all_rows.extend(inner)
                    elif isinstance(inner, dict):
                        all_rows.append(inner)
                    elif isinstance(inner, str):
                        try:
                            parsed_inner = json.loads(inner)
                            if isinstance(parsed_inner, list):
                                all_rows.extend(parsed_inner)
                            else:
                                all_rows.append(parsed_inner)
                        except (json.JSONDecodeError, TypeError):
                            pass
                return all_rows
            return data
        # Dict with result key
        if isinstance(data, dict):
            if "sql_id" in data and "result" in data:
                return unwrap(data["result"])
            if "result" in data:
                return unwrap(data["result"])
            return [data]
        return []

    return unwrap(result)


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient weight, NPO duration, and surgical context from EHR."""

    # Query vital signs for weight
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, weight, height, heart_rate, systolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )

    # Query admission record for NPO and surgical context
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, present_illness, document_content, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        }
    )

    # Query examination reports for surgical context
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, exam_item_name, medical_history, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 1
            """
        }
    )

    vitals_data = parse_mcp_result(vitals_result)
    admission_data = parse_mcp_result(admission_result)
    exam_data = parse_mcp_result(exam_result)

    # Fallback: if no weight from vitals, try patient_information
    if not vitals_data or not any(v.get("weight") for v in vitals_data):
        pi_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, weight, height
                FROM patient_information
                WHERE patient_id = '{patient_id}'
                LIMIT 1
                """
            }
        )
        pi_data = parse_mcp_result(pi_result)
        if pi_data:
            # Merge into vitals_data
            vitals_data = pi_data

    return {
        "vitals": vitals_data,
        "admission": admission_data,
        "exams": exam_data
    }


def parse_numeric(value) -> float:
    """Extract numeric value from a string that may contain units (e.g., '118 kg', '180 cm')."""
    import re
    if value is None:
        raise ValueError("Cannot parse None as numeric value")
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    match = re.search(r'([0-9]+\.?[0-9]*)', s)
    if match:
        return float(match.group(1))
    raise ValueError(f"Cannot extract numeric value from '{s}'")


def calculate_ibw(height_cm: float, sex: str = "male") -> float:
    """Calculate Ideal Body Weight using the Devine formula.
    
    Male:   IBW (kg) = 50 + 2.3 × (height_in_inches − 60)
    Female: IBW (kg) = 45.5 + 2.3 × (height_in_inches − 60)
    
    For patients ≤ 60 inches (152.4 cm), IBW defaults to base weight (50 or 45.5 kg).
    """
    height_inches = height_cm / 2.54
    if sex.lower() in ["female", "f"]:
        base = 45.5
    else:
        base = 50.0
    
    if height_inches > 60:
        ibw = base + 2.3 * (height_inches - 60)
    else:
        ibw = base
    
    return round(ibw, 1)


def extract_npo_hours(data: dict) -> float:
    """Extract NPO duration from clinical text, defaulting to 8 hours if not found."""
    # Search admission and exam records for NPO mention
    for source_key in ["admission", "exams"]:
        records = data.get(source_key, [])
        for record in records:
            for field in ["present_illness", "document_content", "medical_history"]:
                text = record.get(field, "") or ""
                if "NPO" in text.upper():
                    # Try to extract number near NPO
                    import re
                    match = re.search(r'NPO\s*(?:approximately\s*)?(?:for\s*)?(\d+(?:\.\d+)?)\s*hours?', text, re.IGNORECASE)
                    if match:
                        return float(match.group(1))
    return 8.0  # Default NPO duration


def infer_surgical_severity(data: dict) -> str:
    """Infer surgical severity from clinical context."""
    # Combine all clinical text
    all_text = ""
    for source_key in ["admission", "exams"]:
        records = data.get(source_key, [])
        for record in records:
            for field in ["present_illness", "document_content", "medical_history", "admission_diagnosis", "exam_conclusion"]:
                all_text += " " + (record.get(field, "") or "")

    all_text_lower = all_text.lower()

    # Keywords for severe surgery
    severe_keywords = ["damage-control", "damage control", "emergent", "hemorrhage",
                       "hemorrhagic shock", "bowel resection", "trauma", "major trauma"]
    moderate_keywords = ["open cholecystectomy", "open appendectomy", "moderate"]
    minimal_keywords = ["hernia repair", "laparoscopy", "laparoscopic", "minimal"]

    for kw in severe_keywords:
        if kw in all_text_lower:
            return "Severe"
    for kw in moderate_keywords:
        if kw in all_text_lower:
            return "Moderate"
    for kw in minimal_keywords:
        if kw in all_text_lower:
            return "Minimal"

    return "Moderate"  # Default to moderate if unclear


def calculate_maintenance_rate(weight_kg: float) -> float:
    """Calculate base hourly maintenance rate using the 4-2-1 rule."""
    if weight_kg <= 10:
        return 4.0 * weight_kg
    elif weight_kg <= 20:
        return 4.0 * 10 + 2.0 * (weight_kg - 10)
    else:
        return 4.0 * 10 + 2.0 * 10 + 1.0 * (weight_kg - 20)


def calculate_npo_deficit(maintenance_rate: float, npo_hours: float) -> float:
    """Calculate total NPO fluid deficit."""
    return maintenance_rate * npo_hours


def calculate_surgical_stress_rate(weight_kg: float, severity: str) -> float:
    """Calculate additional hourly fluid rate based on surgical severity."""
    severity_rates = {
        "Minimal": 2.0,   # 2 mL/kg/hr
        "Moderate": 4.0,  # 4 mL/kg/hr
        "Severe": 4.0     # 4 mL/kg/hr
    }
    rate_per_kg = severity_rates.get(severity, 4.0)
    return rate_per_kg * weight_kg


def calculate_intraoperative_fluids(weight_kg: float, npo_hours: float, surgical_severity: str) -> dict:
    """Main calculation function for intraoperative fluid dosing."""

    # Step 1: Base hourly maintenance rate (4-2-1 rule)
    maintenance_rate = calculate_maintenance_rate(weight_kg)

    # Step 2: NPO fluid deficit
    npo_deficit = calculate_npo_deficit(maintenance_rate, npo_hours)

    # Step 3: Surgical stress adjustment
    surgical_stress_rate = calculate_surgical_stress_rate(weight_kg, surgical_severity)

    # Step 4: Total hourly intraoperative fluid rate
    total_hourly_rate = maintenance_rate + surgical_stress_rate

    # Deficit replacement schedule (clinical convention)
    deficit_replacement = {
        "hour_1": npo_deficit * 0.50,
        "hour_2": npo_deficit * 0.25,
        "hour_3": npo_deficit * 0.25
    }

    # Effective hourly rates including deficit replacement
    effective_rates = {
        "hour_1": total_hourly_rate + deficit_replacement["hour_1"],
        "hour_2": total_hourly_rate + deficit_replacement["hour_2"],
        "hour_3": total_hourly_rate + deficit_replacement["hour_3"],
        "hour_4_plus": total_hourly_rate
    }

    return {
        "weight_kg": weight_kg,
        "npo_hours": npo_hours,
        "surgical_severity": surgical_severity,
        "maintenance_rate_ml_hr": round(maintenance_rate, 1),
        "npo_deficit_ml": round(npo_deficit, 1),
        "surgical_stress_rate_ml_hr": round(surgical_stress_rate, 1),
        "total_hourly_rate_ml_hr": round(total_hourly_rate, 1),
        "deficit_replacement_schedule": {
            "hour_1_ml": round(deficit_replacement["hour_1"], 1),
            "hour_2_ml": round(deficit_replacement["hour_2"], 1),
            "hour_3_ml": round(deficit_replacement["hour_3"], 1)
        },
        "effective_hourly_rates": {
            "hour_1_ml_hr": round(effective_rates["hour_1"], 1),
            "hour_2_ml_hr": round(effective_rates["hour_2"], 1),
            "hour_3_ml_hr": round(effective_rates["hour_3"], 1),
            "hour_4_plus_ml_hr": round(effective_rates["hour_4_plus"], 1)
        },
        "clinical_notes": [
            "Prioritize blood products over crystalloid in active hemorrhage (MTP active).",
            "Use balanced crystalloids (Lactated Ringer's or Plasmalyte) to avoid hyperchloremic acidosis.",
            "Target urine output >= 0.5 mL/kg/hr to assess tissue perfusion.",
            "Limit crystalloid to avoid dilutional coagulopathy; use as bridge to blood products.",
            "Adjust rates dynamically based on hemodynamic response, lactate/base excess, and surgical field."
        ]
    }


async def main():
    parser = argparse.ArgumentParser(description="Intraoperative Fluid Dosing in Adult Patients")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--use_ibw", action="store_true", default=False,
                        help="Use Ideal Body Weight (Devine formula) instead of actual weight for calculations. "
                             "Recommended for obese patients to avoid fluid overestimation.")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data from EHR
        data = await get_patient_data(patient_id, manager)

        # Extract weight
        vitals = data.get("vitals", [])
        if not vitals:
            print(json.dumps({"error": f"No vital signs found for patient {patient_id}"}))
            sys.exit(1)

        weight_str = vitals[0].get("weight")
        if not weight_str:
            print(json.dumps({"error": f"No weight found for patient {patient_id}"}))
            sys.exit(1)

        actual_weight_kg = parse_numeric(weight_str)

        if actual_weight_kg < 20:
            print(json.dumps({"error": f"Weight {actual_weight_kg} kg is below the 20 kg minimum for this calculator."}))
            sys.exit(1)

        # Extract NPO hours
        npo_hours = extract_npo_hours(data)

        # Infer surgical severity
        surgical_severity = infer_surgical_severity(data)

        # Determine weight to use for calculations
        weight_kg = actual_weight_kg
        ibw_kg = None
        weight_used = "Actual Body Weight"

        if args.use_ibw:
            # Extract height for IBW calculation
            height_str = vitals[0].get("height")
            if not height_str:
                print(json.dumps({"error": f"Cannot calculate IBW: no height found for patient {patient_id}"}))
                sys.exit(1)
            height_cm = parse_numeric(height_str)

            # Determine sex - default to male if not available
            sex = "male"
            pi_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""
                    SELECT patient_id, gender
                    FROM patient_information
                    WHERE patient_id = '{patient_id}'
                    LIMIT 1
                    """
                }
            )
            pi_data = parse_mcp_result(pi_result)
            if pi_data and pi_data[0].get("gender"):
                sex = str(pi_data[0]["gender"]).lower()

            ibw_kg = calculate_ibw(height_cm, sex)
            weight_kg = ibw_kg
            weight_used = "Ideal Body Weight (Devine formula)"

        # Calculate intraoperative fluids
        result = calculate_intraoperative_fluids(weight_kg, npo_hours, surgical_severity)

        # Add weight context information
        result["weight_used"] = weight_used
        result["actual_weight_kg"] = actual_weight_kg
        if ibw_kg is not None:
            result["ibw_kg"] = ibw_kg

        # Output
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
