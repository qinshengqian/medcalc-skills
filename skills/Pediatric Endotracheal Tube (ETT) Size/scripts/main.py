import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="Pediatric Endotracheal Tube (ETT) Size Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP Manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient age from visit_inpatient table
    sql_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.patient_id, p.patient_name, p.gender, p.birth_date, 
                   v.patient_age, v.patient_age_unit
            FROM patient_information p 
            LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id 
            WHERE p.patient_id = '{patient_id}'
            """
        }
    )

    # Parse SQL result
    if isinstance(sql_result, str):
        # The result might be a JSON string or a string representation of a list
        try:
            sql_data = json.loads(sql_result)
        except json.JSONDecodeError:
            # Try evaluating as Python literal
            import ast
            sql_data = ast.literal_eval(sql_result)
    elif isinstance(sql_result, dict) and "result" in sql_result:
        # MCP might wrap the result in a dict with a "result" key
        inner = sql_result["result"]
        if isinstance(inner, str):
            try:
                sql_data = json.loads(inner)
            except json.JSONDecodeError:
                import ast
                sql_data = ast.literal_eval(inner)
        else:
            sql_data = inner
    else:
        sql_data = sql_result

    if not sql_data or len(sql_data) == 0:
        print(json.dumps({"error": f"No patient found with ID: {patient_id}"}))
        await manager.cleanup()
        return

    # Unwrap the SQL result structure: [{'sql_id': 0, 'result': [{...}]}]
    if isinstance(sql_data, list) and len(sql_data) > 0 and isinstance(sql_data[0], dict) and 'result' in sql_data[0]:
        # Extract the actual records from the nested 'result' field
        records = sql_data[0]['result']
        if isinstance(records, list) and len(records) > 0:
            patient_record = records[0]
        else:
            patient_record = records
    elif isinstance(sql_data, list) and len(sql_data) > 0:
        patient_record = sql_data[0]
    else:
        patient_record = sql_data

    age = patient_record.get("patient_age")
    age_unit = patient_record.get("patient_age_unit", "years")

    # Convert age to years if needed
    if age_unit and "month" in age_unit.lower():
        age_years = age / 12.0
    elif age_unit and "day" in age_unit.lower():
        age_years = age / 365.25
    else:
        age_years = float(age) if age else 0

    # Pediatric ETT Size Calculations
    # Uncuffed ETT: (Age/4) + 4
    uncuffed_ett = (age_years / 4) + 4

    # Cuffed ETT: (Age/4) + 3.5
    cuffed_ett = (age_years / 4) + 3.5

    # ETT Insertion Depth (oral): (Age/2) + 12
    ett_depth = (age_years / 2) + 12

    # Prepare results
    results = {
        "patient_id": patient_id,
        "age": age,
        "age_unit": age_unit,
        "age_years": age_years,
        "uncuffed_ett_size_mm": round(uncuffed_ett, 1),
        "cuffed_ett_size_mm": round(cuffed_ett, 1),
        "ett_depth_oral_cm": round(ett_depth, 1),
        "formulas_used": {
            "uncuffed_ett": "(Age/4) + 4",
            "cuffed_ett": "(Age/4) + 3.5",
            "ett_depth_oral": "(Age/2) + 12"
        },
        "clinical_notes": [
            f"For a {int(age_years)}-year-old patient:",
            f"Uncuffed ETT internal diameter: {round(uncuffed_ett, 1)} mm",
            f"Cuffed ETT internal diameter: {round(cuffed_ett, 1)} mm",
            f"Oral ETT insertion depth: {round(ett_depth, 1)} cm",
            "Always have tubes one size larger and one size smaller available.",
            "Confirm placement with capnography and bilateral breath sounds."
        ]
    }

    print(json.dumps(results, indent=2))
    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())