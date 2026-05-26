#!/usr/bin/env python3
"""
Naloxone Drip Dosing Calculator

Calculates the recommended naloxone continuous infusion rate based on
the total bolus dose required in the first hour to reverse opioid-induced
respiratory depression.

Protocol:
- Infusion Rate = 2/3 × Total Bolus Dose (mg) administered in first hour
- Titrate by 0.04 mg/hr every 15 minutes based on clinical response
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_naloxone_bolus(orders: list) -> dict:
    """
    Extract naloxone bolus information from inpatient orders.

    Looks for:
    1. Naloxone IV push orders (bolus doses)
    2. The total bolus dose from special_execution_dose field if available
    3. Naloxone infusion orders (current drip rate)

    Returns dict with bolus and infusion details.
    """
    bolus_info = {
        "total_bolus_dose_mg": None,
        "bolus_orders": [],
        "current_infusion_rate_mg_per_hr": None,
        "infusion_order": None,
    }

    for order in orders:
        order_name = (order.get("order_name") or "").lower()

        # Identify naloxone bolus orders (injection, not infusion, not buprenorphine-naloxone)
        if "naloxone" in order_name and "infusion" not in order_name and "buprenorphine" not in order_name:
            special_dose = order.get("special_execution_dose") or ""
            order_advice = order.get("order_advice") or ""

            bolus_info["bolus_orders"].append({
                "order_name": order.get("order_name"),
                "once_dose": order.get("once_dose"),
                "dose_unit": order.get("dose_unit"),
                "frequency": order.get("frequency"),
                "usage": order.get("usage"),
                "special_execution_dose": order.get("special_execution_dose"),
            })

            # Try to parse total dose from special_execution_dose field
            # Only update if we haven't found a total yet, or if this one has 'total'/'cumulative' language
            # which is more authoritative than summing individual doses
            total_from_special = _parse_total_dose_from_text(special_dose)
            if total_from_special is not None:
                bolus_info["total_bolus_dose_mg"] = total_from_special

            # Also try order_advice if no total found yet
            if bolus_info["total_bolus_dose_mg"] is None:
                total_from_advice = _parse_total_dose_from_text(order_advice)
                if total_from_advice is not None:
                    bolus_info["total_bolus_dose_mg"] = total_from_advice

        # Identify naloxone infusion orders
        elif "naloxone" in order_name and "infusion" in order_name:
            bolus_info["current_infusion_rate_mg_per_hr"] = order.get("once_dose")
            bolus_info["infusion_order"] = {
                "order_name": order.get("order_name"),
                "once_dose": order.get("once_dose"),
                "dose_unit": order.get("dose_unit"),
                "frequency": order.get("frequency"),
                "order_advice": order.get("order_advice"),
            }

    # Fallback: if no cumulative dose found, sum individual bolus doses
    if bolus_info["total_bolus_dose_mg"] is None and bolus_info["bolus_orders"]:
        total = 0.0
        for bolus in bolus_info["bolus_orders"]:
            dose = bolus.get("once_dose")
            unit = (bolus.get("dose_unit") or "").lower()
            if dose is not None and unit == "mg":
                total += float(dose)
        if total > 0:
            bolus_info["total_bolus_dose_mg"] = round(total, 4)

    return bolus_info


def _parse_total_dose_from_text(text: str) -> float | None:
    """
    Parse a total/cumulative naloxone dose from a text field.

    Expected formats:
      "Total naloxone administered in first hour: 0.28 mg"
      "Total naloxone first hour 0.24 mg"
      "Total dose 0.24 mg"
      "Cumulative dose: 0.24 mg"
      "Cumulative naloxone in first hour: 1.2 mg IV."
      "Total 0.24 mg administered in the first hour with clinical improvement."

    Returns the dose in mg as a float, or None if no match found.
    """
    if not text:
        return None

    text_lower = text.lower()

    # Pattern 1: "Total naloxone administered in first hour: X mg"
    if "total naloxone" in text_lower:
        match = re.search(r'(\d+\.?\d*)\s*mg', text)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass

    # Pattern 2: "Total dose X mg"
    match = re.search(r'total\s+dose\s+(\d+\.?\d*)\s*mg', text, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            pass

    # Pattern 3: "Cumulative dose: X mg" or "Cumulative dose X mg"
    match = re.search(r'cumulative\s+dose:?\s*(\d+\.?\d*)\s*mg', text, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            pass

    # Pattern 4: "Cumulative naloxone in first hour: X mg IV."
    if "cumulative naloxone" in text_lower:
        match = re.search(r'(\d+\.?\d*)\s*mg', text)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass

    # Pattern 5: "Total X mg administered"
    match = re.search(r'total\s+(\d+\.?\d*)\s*mg\s+administered', text, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            pass

    # Pattern 6: "to total X mg in first hour" or "to total X mg"
    match = re.search(r'to\s+total\s+(\d+\.?\d*)\s*mg', text, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            pass

    return None


def calculate_naloxone_drip(total_bolus_dose_mg: float) -> dict:
    """
    Calculate naloxone drip dosing parameters.

    Based on the Goldfrank/MD Calc protocol:
    - Recommended infusion rate = 2/3 × total bolus dose
    - Titration increment = 0.04 mg/hr every 15 minutes

    Args:
        total_bolus_dose_mg: Total naloxone bolus (mg) given in the first hour

    Returns:
        Dict with calculated dosing parameters
    """
    recommended_rate = (2.0 / 3.0) * total_bolus_dose_mg

    # Round to nearest 0.01 mg/hr for practical dosing
    recommended_rate_rounded = round(recommended_rate, 2)

    return {
        "total_bolus_dose_mg": total_bolus_dose_mg,
        "recommended_infusion_rate_mg_per_hr": recommended_rate_rounded,
        "titration_increment_mg_per_hr": 0.04,
        "titration_interval_minutes": 15,
        "calculation_formula": f"2/3 × {total_bolus_dose_mg} mg = {recommended_rate:.4f} mg/hr ≈ {recommended_rate_rounded} mg/hr",
        "clinical_notes": [
            "Titrate by 0.04 mg/hr every 15 min based on clinical response.",
            "Increase if RR drops, sedation deepens, or oxygenation deteriorates.",
            "Decrease if signs of withdrawal emerge (tachycardia, agitation, diaphoresis).",
            "In chronic opioid users, use minimum effective dose to avoid precipitating withdrawal.",
            "Monitor RR, SpO2, EtCO2, sedation level (RASS/Pasero), and withdrawal signs (COWS).",
            "Wean by 0.04 mg/hr every 1-2 hours once clinically stable.",
        ],
    }


async def main(patient_id: str):
    """
    Main function to calculate Naloxone Drip Dosing for a given patient.

    Args:
        patient_id: The patient identifier to query from the EHR
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query naloxone-related medication orders for this patient
        sql_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name, once_dose, dose_unit, frequency, usage,
                       order_class, order_type, special_execution_dose,
                       order_advice, order_begin_time, order_end_time,
                       execution_time, order_state_name
                FROM order_inpatient
                WHERE patient_id = '{patient_id}'
                    AND is_valid = true
                    AND order_name ILIKE '%naloxone%'
                ORDER BY execution_time DESC NULLS LAST
                """
            }
        )

        # Parse SQL result - MCP manager returns list of dicts with 'result' key
        orders = []
        if isinstance(sql_result, str):
            result_data = json.loads(sql_result)
        else:
            result_data = sql_result

        # Handle the nested MCP result structure
        if isinstance(result_data, list) and len(result_data) > 0:
            first_item = result_data[0]
            if isinstance(first_item, dict) and "result" in first_item:
                inner = first_item["result"]
                if isinstance(inner, str):
                    orders = json.loads(inner)
                elif isinstance(inner, list):
                    orders = inner
                else:
                    orders = [inner]
            else:
                orders = result_data
        elif isinstance(result_data, dict):
            if "result" in result_data:
                inner = result_data["result"]
                if isinstance(inner, str):
                    orders = json.loads(inner)
                elif isinstance(inner, list):
                    orders = inner
                else:
                    orders = [inner]
            else:
                orders = [result_data]

        # Extract naloxone bolus information
        bolus_info = parse_naloxone_bolus(orders)

        # Validate we have the required bolus dose
        if bolus_info["total_bolus_dose_mg"] is None:
            print("ERROR: Could not determine total naloxone bolus dose from orders.")
            print("Ensure the patient has naloxone bolus orders with total dose documented.")
            sys.exit(1)

        # Calculate drip dosing
        dosing = calculate_naloxone_drip(bolus_info["total_bolus_dose_mg"])

        # Build and print comprehensive result
        output = {
            "patient_id": patient_id,
            "calculator": "Naloxone Drip Dosing",
            "input_data": {
                "total_bolus_dose_mg": bolus_info["total_bolus_dose_mg"],
                "bolus_orders": bolus_info["bolus_orders"],
                "current_infusion_rate_mg_per_hr": bolus_info["current_infusion_rate_mg_per_hr"],
            },
            "results": dosing,
        }

        print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Naloxone Drip Dosing Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to calculate naloxone drip dosing for"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
