import argparse
import os
import json
import asyncio
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP result which may be a string or dict containing JSON."""
    if result is None:
        return None
    if isinstance(result, dict):
        data = result.get("result", result)
    else:
        data = result
    if isinstance(data, str):
        try:
            parsed = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return None
    else:
        parsed = data
    # The parsed data may be a list of dicts with sql_id and result fields
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and "result" in inner:
            inner_data = inner["result"]
            if isinstance(inner_data, str):
                try:
                    return json.loads(inner_data)
                except (json.JSONDecodeError, TypeError):
                    return inner_data
            return inner_data
        return parsed
    return parsed


async def main():
    parser = argparse.ArgumentParser(description='Calculate Corrected Reticulocyte Percentage and RPI')
    parser.add_argument('--patient_id', required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient gender
    gender_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}' AND is_valid = true LIMIT 1"
        }
    )
    gender = None
    parsed_gender = parse_mcp_result(gender_result)
    if isinstance(parsed_gender, list) and len(parsed_gender) > 0:
        row = parsed_gender[0]
        if isinstance(row, dict):
            gender = row.get("gender", None)

    # Query reticulocyte percentage from laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND (test_item_name ILIKE '%reticul%percent%' OR test_item_name ILIKE '%reticulocyte%')
                AND is_valid = true
                ORDER BY report_time DESC
                LIMIT 1
            """
        }
    )

    reticulocyte_pct = None
    parsed_retic = parse_mcp_result(lab_result)
    if isinstance(parsed_retic, list) and len(parsed_retic) > 0:
        row = parsed_retic[0]
        if isinstance(row, dict):
            try:
                reticulocyte_pct = float(row["test_result"])
            except (ValueError, TypeError, KeyError):
                pass

    # Query hematocrit from laboratory results
    hct_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND (test_item_name ILIKE '%hematocrit%' OR test_item_name ILIKE '%HCT%')
                AND is_valid = true
                ORDER BY report_time DESC
                LIMIT 1
            """
        }
    )

    hematocrit = None
    parsed_hct = parse_mcp_result(hct_result)
    if isinstance(parsed_hct, list) and len(parsed_hct) > 0:
        row = parsed_hct[0]
        if isinstance(row, dict):
            try:
                hematocrit = float(row["test_result"])
            except (ValueError, TypeError, KeyError):
                pass

    await manager.cleanup()

    # Determine normal hematocrit based on gender
    if gender and gender.lower() in ['male', 'm']:
        normal_hct = 45.0
    else:
        normal_hct = 42.0

    # Calculate Corrected Reticulocyte Percentage
    if reticulocyte_pct is not None and hematocrit is not None:
        crp = reticulocyte_pct * (hematocrit / normal_hct)
    else:
        crp = None

    # Determine maturation time based on hematocrit
    maturation_time = None
    if hematocrit is not None:
        if hematocrit >= 40:
            maturation_time = 1.0
        elif hematocrit >= 35:
            maturation_time = 1.5
        elif hematocrit >= 25:
            maturation_time = 2.0
        elif hematocrit >= 15:
            maturation_time = 2.5
        else:
            maturation_time = 3.0

    # Calculate RPI
    rpi = None
    if crp is not None and maturation_time is not None:
        rpi = crp / maturation_time

    # Output results
    print(f"Patient ID: {patient_id}")
    print(f"Gender: {gender}")
    print(f"Reticulocyte Percentage: {reticulocyte_pct}%")
    print(f"Hematocrit: {hematocrit}%")
    print(f"Normal Hematocrit (reference): {normal_hct}%")
    print(f"Corrected Reticulocyte Percentage: {crp:.3f}%" if crp is not None else "Corrected Reticulocyte Percentage: N/A")
    print(f"Maturation Time Correction Factor: {maturation_time}" if maturation_time is not None else "Maturation Time: N/A")
    print(f"Reticulocyte Production Index (RPI): {rpi:.3f}" if rpi is not None else "RPI: N/A")

    # Interpretation
    if rpi is not None:
        if rpi >= 3.0:
            interpretation = "Appropriate/robust bone marrow response (consistent with hemolytic anemia or acute blood loss)"
        elif rpi >= 2.0:
            interpretation = "Adequate bone marrow response (suggests hemolytic process or appropriate compensation)"
        elif rpi >= 1.0:
            interpretation = "Inadequate bone marrow response for degree of anemia (suggests hypoproliferative component)"
        else:
            interpretation = "Markedly inadequate bone marrow response (hypoproliferative - consider iron deficiency, anemia of chronic disease, or marrow failure)"
        print(f"Interpretation: {interpretation}")


if __name__ == "__main__":
    asyncio.run(main())