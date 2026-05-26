#!/usr/bin/env python3
"""
Estimated Ethanol (and Toxic Alcohol) Serum Concentration Based on Ingestion

Estimates the maximum predicted serum concentration of ethanol or toxic alcohols
based on the volume and concentration ingested, assuming a volume of distribution
of 0.6 L/kg.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# Physical properties of alcohols
ALCOHOL_PROPERTIES = {
    "ethanol": {"density": 0.789, "molecular_weight": 46.07},
    "methanol": {"density": 0.792, "molecular_weight": 32.04},
    "ethylene glycol": {"density": 1.113, "molecular_weight": 62.07},
    "diethylene glycol": {"density": 1.118, "molecular_weight": 106.12},
}

# Volume of distribution constant (L/kg)
VD_L_PER_KG = 0.6


def parse_mcp_result(raw_result):
    """Parse MCP SQL query result into a list of row dicts.
    
    The MCP result format is typically:
    [{"sql_id": 0, "result": [row1_dict, row2_dict, ...]}]
    or it could be a string that needs JSON parsing.
    """
    if raw_result is None:
        return []
    
    # If it's a string, try to parse as JSON
    if isinstance(raw_result, str):
        try:
            raw_result = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    
    # If it's a list, check for the nested {"sql_id": ..., "result": [...]} format
    if isinstance(raw_result, list):
        if len(raw_result) > 0 and isinstance(raw_result[0], dict):
            # Check if it has the "result" key (MCP format)
            if "result" in raw_result[0]:
                rows = raw_result[0]["result"]
                if isinstance(rows, list):
                    return rows
            else:
                # Already a list of row dicts
                return raw_result
        return raw_result
    
    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient data from EHR database."""
    # Query vital signs for weight
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, height, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            AND weight IS NOT NULL
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )
    vitals_data = parse_mcp_result(vitals_result)

    # Query admission record for ingestion history
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT present_illness, chief_complaints, document_content, accessory_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            LIMIT 1
            """
        }
    )
    admission_data = parse_mcp_result(admission_result)

    # Query laboratory results for measured levels
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name IN ('Ethylene glycol', 'Methanol', 'Ethanol', 'Osmolality (measured)', 'Bicarbonate (CO2)', 'pH (arterial)')
                 OR test_item_name ILIKE '%ethanol%' OR test_item_name ILIKE '%methanol%'
                 OR test_item_name ILIKE '%ethylene glycol%' OR test_item_name ILIKE '%osmolal%')
            ORDER BY report_time DESC
            """
        }
    )
    labs_data = parse_mcp_result(labs_result)

    return {
        "vitals": vitals_data,
        "admission": admission_data,
        "labs": labs_data,
    }


def parse_ingestion_history(text: str) -> dict:
    """Parse ingestion details from clinical text."""
    result = {
        "alcohol_type": None,
        "amount_mL": None,
        "concentration_percent": None,
    }

    if not text:
        return result

    # Detect alcohol type
    text_lower = text.lower()
    if "ethylene glycol" in text_lower or "antifreeze" in text_lower:
        result["alcohol_type"] = "ethylene glycol"
    elif "methanol" in text_lower:
        result["alcohol_type"] = "methanol"
    elif "diethylene glycol" in text_lower:
        result["alcohol_type"] = "diethylene glycol"
    elif "ethanol" in text_lower or "alcohol" in text_lower:
        result["alcohol_type"] = "ethanol"

    # Detect volume ingested (mL)
    volume_match = re.search(r'(\d+(?:\.\d+)?)\s*mL', text)
    if not volume_match:
        volume_match = re.search(r'(\d+(?:\.\d+)?)\s*ml', text_lower)
    if volume_match:
        result["amount_mL"] = float(volume_match.group(1))

    # Detect concentration (%)
    conc_match = re.search(r'(\d+(?:\.\d+)?)\s*%', text)
    if conc_match:
        result["concentration_percent"] = float(conc_match.group(1))
    # Also check for ~95% pattern
    conc_match2 = re.search(r'~?(\d+(?:\.\d+)?)%', text)
    if conc_match2 and result["concentration_percent"] is None:
        result["concentration_percent"] = float(conc_match2.group(1))

    return result


def calculate_estimated_concentration(
    weight_kg: float,
    alcohol_type: str,
    concentration_percent: float,
    amount_ingested_mL: float,
) -> dict:
    """
    Calculate the estimated maximum serum concentration of an alcohol
    based on ingestion data.

    Formula:
    1. Vd = weight_kg * 0.6 L/kg
    2. mass (g) = volume_ingested (mL) * (concentration_% / 100) * density (g/mL)
    3. moles = mass (g) / molecular_weight (g/mol)
    4. concentration (mmol/L) = (moles / Vd (L)) * 1000
    5. concentration (mg/dL) = concentration (mmol/L) * molecular_weight / 10
    """
    alcohol_key = alcohol_type.lower()
    if alcohol_key not in ALCOHOL_PROPERTIES:
        raise ValueError(f"Unknown alcohol type: {alcohol_type}. "
                         f"Supported types: {list(ALCOHOL_PROPERTIES.keys())}")

    props = ALCOHOL_PROPERTIES[alcohol_key]
    density = props["density"]
    mw = props["molecular_weight"]

    # Volume of distribution
    vd_L = weight_kg * VD_L_PER_KG

    # Mass of pure alcohol ingested (g)
    mass_g = amount_ingested_mL * (concentration_percent / 100.0) * density

    # Moles ingested
    moles = mass_g / mw

    # Estimated serum concentration (mmol/L)
    estimated_mmolL = (moles / vd_L) * 1000.0

    # Estimated serum concentration (mg/dL)
    estimated_mgdL = estimated_mmolL * mw / 10.0

    return {
        "weight_kg": weight_kg,
        "alcohol_type": alcohol_type,
        "concentration_percent": concentration_percent,
        "amount_ingested_mL": amount_ingested_mL,
        "density_g_per_mL": density,
        "molecular_weight_g_per_mol": mw,
        "volume_of_distribution_L": round(vd_L, 2),
        "mass_ingested_g": round(mass_g, 2),
        "moles_ingested": round(moles, 4),
        "estimated_concentration_mmolL": round(estimated_mmolL, 2),
        "estimated_concentration_mgdL": round(estimated_mgdL, 2),
    }


async def main_async(patient_id: str):
    """Main async function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(patient_id, manager)

        # Extract weight from vitals
        weight_kg = None
        vitals = data.get("vitals", [])
        if isinstance(vitals, list) and len(vitals) > 0:
            for row in vitals:
                if isinstance(row, dict) and row.get("weight"):
                    try:
                        weight_kg = float(row["weight"])
                        break
                    except (ValueError, TypeError):
                        pass

        # Parse ingestion history from admission record
        alcohol_type = None
        amount_mL = None
        concentration_percent = None

        admission = data.get("admission", [])
        if isinstance(admission, list):
            for row in admission:
                if isinstance(row, dict):
                    for field in ["present_illness", "document_content", "chief_complaints", "accessory_examination"]:
                        text = row.get(field, "")
                        if text:
                            parsed = parse_ingestion_history(str(text))
                            if parsed["alcohol_type"] and not alcohol_type:
                                alcohol_type = parsed["alcohol_type"]
                            if parsed["amount_mL"] and not amount_mL:
                                amount_mL = parsed["amount_mL"]
                            if parsed["concentration_percent"] and not concentration_percent:
                                concentration_percent = parsed["concentration_percent"]

        # Extract measured lab values
        measured_values = {}
        labs = data.get("labs", [])
        if isinstance(labs, list):
            for row in labs:
                if isinstance(row, dict):
                    test_name = row.get("test_item_name", "")
                    test_result = row.get("test_result", "")
                    unit = row.get("unit", "")
                    try:
                        measured_values[test_name] = {
                            "value": float(test_result),
                            "unit": unit
                        }
                    except (ValueError, TypeError):
                        pass

        # Validate inputs
        if not weight_kg:
            print("ERROR: Could not determine patient weight from EHR.")
            sys.exit(1)
        if not alcohol_type:
            print("ERROR: Could not determine alcohol type from ingestion history.")
            sys.exit(1)
        if not amount_mL:
            print("ERROR: Could not determine amount ingested from ingestion history.")
            sys.exit(1)
        if not concentration_percent:
            print("ERROR: Could not determine concentration from ingestion history.")
            sys.exit(1)

        # Calculate estimated concentration
        result = calculate_estimated_concentration(
            weight_kg=weight_kg,
            alcohol_type=alcohol_type,
            concentration_percent=concentration_percent,
            amount_ingested_mL=amount_mL,
        )

        # Print results
        print("=" * 70)
        print("ESTIMATED SERUM CONCENTRATION BASED ON INGESTION")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        print(f"\n--- Input Parameters ---")
        print(f"  Weight:                       {result['weight_kg']} kg")
        print(f"  Alcohol Type:                 {result['alcohol_type'].title()}")
        print(f"  Ingested Volume:              {result['amount_ingested_mL']} mL")
        print(f"  Product Concentration:        {result['concentration_percent']}%")
        print(f"  Density ({result['alcohol_type'].title()}):          {result['density_g_per_mL']} g/mL")
        print(f"  Molecular Weight:             {result['molecular_weight_g_per_mol']} g/mol")
        print(f"  Volume of Distribution:       {result['volume_of_distribution_L']} L (0.6 L/kg)")

        print(f"\n--- Calculation ---")
        print(f"  Mass of pure alcohol:         {result['mass_ingested_g']} g")
        print(f"  Moles ingested:               {result['moles_ingested']} mol")

        print(f"\n--- Estimated Maximum Serum Concentration ---")
        print(f"  Estimated [alcohol]:          {result['estimated_concentration_mmolL']} mmol/L")
        print(f"  Estimated [alcohol]:          {result['estimated_concentration_mgdL']} mg/dL")

        # Print measured values if available
        if measured_values:
            print(f"\n--- Measured Laboratory Values ---")
            for test_name, val_info in measured_values.items():
                print(f"  {test_name}: {val_info['value']} {val_info['unit']}")

        # Compare estimated vs measured for ethylene glycol or methanol
        eg_names = ["Ethylene glycol", "ethylene glycol"]
        meoh_names = ["Methanol", "methanol"]
        measured_key = None
        for name in eg_names + meoh_names:
            if name in measured_values:
                measured_key = name
                break

        if measured_key and measured_values[measured_key]["unit"] in ("mmol/L", "mg/dL"):
            measured_val = measured_values[measured_key]["value"]
            measured_unit = measured_values[measured_key]["unit"]
            if measured_unit == "mmol/L":
                measured_mmolL = measured_val
                measured_mgdL = measured_val * ALCOHOL_PROPERTIES[alcohol_type.lower()]["molecular_weight"] / 10.0
            else:
                measured_mgdL = measured_val
                measured_mmolL = measured_val * 10.0 / ALCOHOL_PROPERTIES[alcohol_type.lower()]["molecular_weight"]

            ratio = measured_mmolL / result["estimated_concentration_mmolL"]
            print(f"\n--- Comparison ---")
            print(f"  Estimated: {result['estimated_concentration_mmolL']} mmol/L ({result['estimated_concentration_mgdL']} mg/dL)")
            print(f"  Measured:  {measured_mmolL:.2f} mmol/L ({measured_mgdL:.2f} mg/dL)")
            print(f"  Ratio (measured/estimated): {ratio:.2f}")
            if ratio < 0.5:
                print(f"  Interpretation: Measured level is significantly LOWER than expected.")
                print(f"    Possible: Over-reported ingestion, significant metabolism, or emesis.")
            elif ratio > 1.5:
                print(f"  Interpretation: Measured level is significantly HIGHER than expected.")
                print(f"    Possible: Under-reported ingestion or ongoing/chronic exposure.")
            else:
                print(f"  Interpretation: Measured level is roughly CONSISTENT with reported ingestion.")

        # Treatment guidance for ethylene glycol
        if alcohol_type == "ethylene glycol":
            print(f"\n--- Treatment Guidance (Ethylene Glycol) ---")
            print(f"  Treatment threshold (fomepizole): >=20 mg/dL (3.2 mmol/L)")
            print(f"  Dialysis consideration: >=50 mg/dL (8.1 mmol/L)")
            if result['estimated_concentration_mgdL'] >= 50:
                print(f"  >> Estimated level ({result['estimated_concentration_mgdL']:.1f} mg/dL) EXCEEDS dialysis threshold")
                print(f"    Strongly consider hemodialysis in addition to fomepizole.")
            elif result['estimated_concentration_mgdL'] >= 20:
                print(f"  >> Estimated level ({result['estimated_concentration_mgdL']:.1f} mg/dL) exceeds fomepizole threshold")
                print(f"    Initiate fomepizole; consider dialysis if acidosis or AKI present.")

        print("\n" + "=" * 70)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Estimated Ethanol (and Toxic Alcohol) Serum Concentration Based on Ingestion"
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
