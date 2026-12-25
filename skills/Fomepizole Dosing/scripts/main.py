#!/usr/bin/env python3
"""
Fomepizole Dosing Calculator for Toxic Alcohol Ingestion

Calculates loading dose, maintenance dosing, and dialysis-adjusted dosing
for fomepizole (Antizol) based on patient weight.

References:
- Antizol (fomepizole) prescribing information
- Barceloux DG et al. J Toxicol Clin Toxicol. 1999;37(5):537-560.
- Barceloux DG et al. J Toxicol Clin Toxicol. 2002;40(4):415-446.
"""

import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Robustly parse MCP SQL query results into a list of row dicts."""
    data = result
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            return None

    def extract_rows(obj):
        """Recursively extract row data from nested structures."""
        if obj is None:
            return None
        if isinstance(obj, list):
            # Check if it's a list of row dicts (has dict keys like weight, test_item_name, etc.)
            if len(obj) > 0 and isinstance(obj[0], dict):
                first = obj[0]
                # If it has sql_id, it's a wrapper - dig deeper
                if "sql_id" in first and "result" in first:
                    inner = first["result"]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except Exception:
                            pass
                    return extract_rows(inner)
                # Otherwise it's likely actual row data
                return obj
            return obj
        if isinstance(obj, dict):
            # Try common keys for nested results
            for key in ["result", "results", "rows", "data", "content"]:
                if key in obj:
                    inner = obj[key]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except Exception:
                            continue
                    if inner is not None:
                        extracted = extract_rows(inner)
                        if extracted is not None:
                            return extracted
            # Try any list value
            for key in obj:
                val = obj[key]
                if isinstance(val, list) and len(val) > 0:
                    extracted = extract_rows(val)
                    if extracted is not None:
                        return extracted
                elif isinstance(val, str):
                    try:
                        parsed = json.loads(val)
                        extracted = extract_rows(parsed)
                        if extracted is not None:
                            return extracted
                    except Exception:
                        pass
        return None

    return extract_rows(data)


async def get_patient_weight(patient_id):
    """Query patient weight from vital_signs table via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    if not config_path:
        raise ValueError("MCP_CONFIG_PATH not set")

    manager = MCPManager(config_path)
    await manager.initialize()

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT weight FROM vital_signs WHERE patient_id = '" + patient_id + "' AND weight IS NOT NULL ORDER BY measure_time DESC LIMIT 1;"
        }
    )

    await manager.cleanup()
    return parse_weight_result(result, patient_id)


def parse_weight_result(result, patient_id):
    """Parse weight from MCP query result."""
    rows = parse_mcp_result(result)

    if rows and len(rows) > 0:
        row = rows[0]
        if isinstance(row, dict):
            weight_str = row.get("weight", None)
        elif isinstance(row, (list, tuple)):
            weight_str = row[0]
        else:
            weight_str = str(row)

        if weight_str is not None:
            import re
            match = re.search(r'[\d.]+', str(weight_str))
            if match:
                return float(match.group())
            return float(weight_str)

    raise ValueError("Could not retrieve weight for patient " + patient_id)


async def get_patient_labs(patient_id):
    """Query relevant lab values from laboratory_result table via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    if not config_path:
        raise ValueError("MCP_CONFIG_PATH not set")

    manager = MCPManager(config_path)
    await manager.initialize()

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": "SELECT test_item_name, test_result, unit FROM laboratory_result WHERE patient_id = '" + patient_id + "' AND test_item_name IN ('Sodium', 'Chloride', 'Bicarbonate', 'BUN', 'Glucose', 'Creatinine', 'Measured osmolality', 'Ethanol') ORDER BY report_time DESC;"
        }
    )

    await manager.cleanup()

    rows = parse_mcp_result(result)

    labs = {}
    if rows:
        for row in rows:
            if isinstance(row, dict):
                name = row.get("test_item_name", "")
                value = row.get("test_result", "")
                if name not in labs:
                    try:
                        labs[name] = float(value) if value else None
                    except (ValueError, TypeError):
                        labs[name] = value

    return labs


def calculate_fomepizole_dosing(weight_kg, on_dialysis=False):
    """
    Calculate fomepizole dosing based on patient weight and dialysis status.

    Standard dosing:
    - Loading dose: 15 mg/kg IV over 30 minutes
    - Maintenance (doses 1-4): 10 mg/kg IV every 12 hours
    - Maintenance (dose 5+): 15 mg/kg IV every 12 hours

    Dialysis adjustments:
    - During dialysis: dose every 4 hours
    """
    loading_dose_mg = weight_kg * 15
    maintenance_dose_mg = weight_kg * 10
    maintenance_dose_escalated_mg = weight_kg * 15

    loading_volume_ml = loading_dose_mg / 100
    maintenance_volume_ml = maintenance_dose_mg / 100
    escalated_volume_ml = maintenance_dose_escalated_mg / 100

    dosing_schedule = (
        "LOADING DOSE: {} mg ({:.1f} mL) IV over 30 minutes\n"
        "MAINTENANCE (Doses 1-4): {} mg ({:.1f} mL) IV every 12 hours\n"
        "MAINTENANCE (Dose 5+): {} mg ({:.1f} mL) IV every 12 hours\n"
        "\nContinue until toxic alcohol level < 20 mg/dL AND asymptomatic with normal pH."
    ).format(int(loading_dose_mg), loading_volume_ml,
             int(maintenance_dose_mg), maintenance_volume_ml,
             int(maintenance_dose_escalated_mg), escalated_volume_ml)

    dialysis_dosing = (
        "DURING HEMODIALYSIS:\n"
        "  - Administer every 4 hours\n"
        "  - At dialysis initiation:\n"
        "    * If <6h since last dose: do NOT give additional dose\n"
        "    * If 6-12h since last dose: give next scheduled dose ({} mg)\n"
        "    * If >12h since last dose: give loading dose ({} mg)\n"
        "  - After dialysis discontinuation:\n"
        "    * If <1h since last dose: no additional dose\n"
        "    * If 1-3h since last dose: give next scheduled dose ({} mg)\n"
        "    * If >3h since last dose: give loading dose ({} mg)\n"
        "\nDuring dialysis dosing: {} mg IV every 4 hours"
    ).format(int(maintenance_dose_mg), int(loading_dose_mg),
             int(maintenance_dose_mg), int(loading_dose_mg),
             int(maintenance_dose_mg))

    return {
        "weight_kg": weight_kg,
        "loading_dose_mg": loading_dose_mg,
        "loading_dose_volume_ml": loading_volume_ml,
        "maintenance_dose_mg": maintenance_dose_mg,
        "maintenance_dose_volume_ml": maintenance_volume_ml,
        "maintenance_dose_escalated_mg": maintenance_dose_escalated_mg,
        "escalated_dose_volume_ml": escalated_volume_ml,
        "dosing_schedule": dosing_schedule,
        "dialysis_dosing": dialysis_dosing,
        "on_dialysis": on_dialysis,
        "concentration_mg_per_ml": 100,
    }


async def main_async(patient_id):
    """Main async function to calculate fomepizole dosing."""
    sep = "=" * 60
    sep2 = "-" * 60

    print(sep)
    print("FOMEPIZOLE DOSING CALCULATOR")
    print("Patient ID: " + patient_id)
    print(sep)

    # Get patient weight
    weight_kg = None
    try:
        weight_kg = await get_patient_weight(patient_id)
    except Exception as e:
        print("Could not fetch weight via MCP: {}".format(e))
        # Fallback: try direct DB connection
        try:
            import psycopg2
            conn = psycopg2.connect(
                host=os.environ.get("DB_HOST", "localhost"),
                port=os.environ.get("DB_PORT", "5432"),
                dbname=os.environ.get("DB_NAME", "ehr"),
                user=os.environ.get("DB_USER", "postgres"),
                password=os.environ.get("DB_PASSWORD", "")
            )
            cur = conn.cursor()
            cur.execute("SELECT weight FROM vital_signs WHERE patient_id = %s AND weight IS NOT NULL ORDER BY measure_time DESC LIMIT 1;", (patient_id,))
            row = cur.fetchone()
            if row:
                match = __import__('re').search(r'[\d.]+', str(row[0]))
                weight_kg = float(match.group()) if match else float(row[0])
            cur.close()
            conn.close()
        except Exception as e2:
            print("Could not fetch weight via direct DB: {}".format(e2))

    if weight_kg is None:
        print("ERROR: Could not retrieve patient weight.")
        return

    print("\nPatient Weight: {} kg".format(weight_kg))

    # Get relevant labs
    labs = {}
    try:
        labs = await get_patient_labs(patient_id)
    except Exception:
        pass

    if labs:
        print("\nRelevant Lab Values:")
        for name, value in labs.items():
            print("  {}: {}".format(name, value))

    # Calculate dosing
    results = calculate_fomepizole_dosing(weight_kg)

    print("\n" + sep2)
    print("FOMEPIZOLE DOSING RECOMMENDATIONS")
    print(sep2)
    print("\n" + results['dosing_schedule'])
    print("\n" + sep2)
    print("HEMODIALYSIS ADJUSTMENTS")
    print(sep2)
    print("\n" + results['dialysis_dosing'])
    print(sep2)
    print("\nSUMMARY")
    print(sep2)
    print("  Weight:                      {} kg".format(int(results['weight_kg'])))
    print("  Loading Dose:                {} mg ({:.1f} mL) IV over 30 min".format(int(results['loading_dose_mg']), results['loading_dose_volume_ml']))
    print("  Maintenance (Doses 1-4):     {} mg ({:.1f} mL) IV q12h".format(int(results['maintenance_dose_mg']), results['maintenance_dose_volume_ml']))
    print("  Maintenance (Dose 5+):       {} mg ({:.1f} mL) IV q12h".format(int(results['maintenance_dose_escalated_mg']), results['escalated_dose_volume_ml']))
    print("  Dialysis dosing:             {} mg IV q4h during HD".format(int(results['maintenance_dose_mg'])))
    print("  Concentration:               {} mg/mL (1 g/10 mL vial)".format(results['concentration_mg_per_ml']))


def main():
    parser = argparse.ArgumentParser(description="Fomepizole Dosing Calculator for Toxic Alcohol Ingestion")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID for EHR data retrieval")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
