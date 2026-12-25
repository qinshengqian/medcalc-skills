import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def get_lab_value(manager, patient_id, test_item_name, sample_name):
    """Query a specific lab value from the database."""
    query = f"""
    SELECT test_result, normal_high, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '{test_item_name}'
      AND sample_name ILIKE '{sample_name}'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    
    try:
        # Parse the response string to JSON
        if isinstance(result, str):
            data = json.loads(result)
        else:
            data = result
        
        # Response format: [{"sql_id": 0, "result": [{"test_result": ..., ...}]}]
        if isinstance(data, list) and len(data) > 0:
            outer = data[0]
            if isinstance(outer, dict) and 'result' in outer:
                rows = outer['result']
                if isinstance(rows, str):
                    rows = json.loads(rows)
                if isinstance(rows, list) and len(rows) > 0:
                    return rows[0]
        elif isinstance(data, dict) and 'result' in data:
            rows = data['result']
            if isinstance(rows, str):
                rows = json.loads(rows)
            if isinstance(rows, list) and len(rows) > 0:
                return rows[0]
    except Exception as e:
        print(f"ERROR: Exception parsing result for {test_item_name}: {e}")
    
    return None


async def calculate_lights_criteria(patient_id):
    """Calculate Light's Criteria for classifying pleural effusions."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch required lab values
        pf_protein_row = await get_lab_value(manager, patient_id, "Protein (pleural fluid)", "Pleural fluid%")
        pf_ldh_row = await get_lab_value(manager, patient_id, "LDH (pleural fluid)", "Pleural fluid%")
        serum_protein_row = await get_lab_value(manager, patient_id, "Total protein", "Serum")
        serum_ldh_row = await get_lab_value(manager, patient_id, "LDH (serum)", "Serum")

        # Extract values
        pf_protein = float(pf_protein_row["test_result"]) if pf_protein_row else None
        pf_ldh = float(pf_ldh_row["test_result"]) if pf_ldh_row else None
        serum_protein = float(serum_protein_row["test_result"]) if serum_protein_row else None
        serum_ldh = float(serum_ldh_row["test_result"]) if serum_ldh_row else None
        serum_ldh_uln = float(serum_ldh_row["normal_high"]) if serum_ldh_row and serum_ldh_row["normal_high"] else None

        # Validate inputs
        missing = []
        if pf_protein is None:
            missing.append("Pleural Fluid Protein")
        if pf_ldh is None:
            missing.append("Pleural Fluid LDH")
        if serum_protein is None:
            missing.append("Serum Total Protein")
        if serum_ldh is None:
            missing.append("Serum LDH")
        if serum_ldh_uln is None:
            missing.append("Serum LDH Upper Limit of Normal")

        if missing:
            print(f"ERROR: Missing required lab values: {', '.join(missing)}")
            return

        # Calculate Light's Criteria
        protein_ratio = pf_protein / serum_protein
        ldh_ratio = pf_ldh / serum_ldh
        ldh_threshold = (2.0 / 3.0) * serum_ldh_uln

        criterion_1_met = protein_ratio > 0.5
        criterion_2_met = ldh_ratio > 0.6
        criterion_3_met = pf_ldh > ldh_threshold

        any_criterion_met = criterion_1_met or criterion_2_met or criterion_3_met
        classification = "Exudative" if any_criterion_met else "Transudative"

        # Output results
        print("=" * 60)
        print("Light's Criteria for Exudative Effusions")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Input Values:")
        print(f"  Pleural Fluid Protein:     {pf_protein} g/dL")
        print(f"  Pleural Fluid LDH:         {pf_ldh} U/L")
        print(f"  Serum Total Protein:       {serum_protein} g/dL")
        print(f"  Serum LDH:                 {serum_ldh} U/L")
        print(f"  Serum LDH ULN:             {serum_ldh_uln} U/L")
        print()
        print("Light's Criteria Evaluation:")
        print(f"  Criterion 1 - Protein Ratio:  {pf_protein} / {serum_protein} = {protein_ratio:.3f}")
        print(f"    Threshold: > 0.5  →  {'POSITIVE (met)' if criterion_1_met else 'NEGATIVE (not met)'}")
        print()
        print(f"  Criterion 2 - LDH Ratio:      {pf_ldh} / {serum_ldh} = {ldh_ratio:.3f}")
        print(f"    Threshold: > 0.6  →  {'POSITIVE (met)' if criterion_2_met else 'NEGATIVE (not met)'}")
        print()
        print(f"  Criterion 3 - PF LDH > 2/3 ULN: {pf_ldh} > {ldh_threshold:.2f}")
        print(f"    Threshold: > {ldh_threshold:.2f}  →  {'POSITIVE (met)' if criterion_3_met else 'NEGATIVE (not met)'}")
        print()
        print("=" * 60)
        print(f"CLASSIFICATION: {classification}")
        print(f"  Criteria met: {sum([criterion_1_met, criterion_2_met, criterion_3_met])} of 3")
        print("=" * 60)

        if classification == "Exudative":
            print()
            print("Interpretation: This effusion is EXUDATIVE. At least one of")
            print("Light's criteria is positive, indicating a local pleural process.")
            print("Consider further evaluation for infection, malignancy, pulmonary")
            print("embolism, or other causes of exudative effusion.")
        else:
            print()
            print("Interpretation: This effusion is TRANSUDATIVE. None of Light's")
            print("criteria are met, suggesting a systemic process such as heart")
            print("failure, cirrhosis, or nephrotic syndrome.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Light's Criteria for Exudative Effusions")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(calculate_lights_criteria(args.patient_id))
