import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str):
    """Query the EHR database for ANC and ALC values."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for absolute neutrophil count
    anc_query = """
    SELECT test_result
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%Absolute Neutrophil Count%'
           OR test_item_name ILIKE '%Neutrophils, Absolute%'
           OR test_item_name ILIKE '%Neutrophil%Absolute%')
      AND is_valid = true
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1
    """.format(patient_id=patient_id)

    result_anc = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": anc_query}
    )

    # Query for absolute lymphocyte count
    alc_query = """
    SELECT test_result
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%Absolute Lymphocyte Count%'
           OR test_item_name ILIKE '%ALC%'
           OR test_item_name ILIKE '%Lymphocytes, Absolute%'
           OR test_item_name ILIKE '%Lymphocyte%Absolute%')
      AND is_valid = true
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1
    """.format(patient_id=patient_id)

    result_alc = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": alc_query}
    )

    await manager.cleanup()

    return result_anc, result_alc


def extract_test_result(raw_result, patient_id, value_name):
    """Extract test_result value from MCP SQL query result, handling various formats."""
    # Convert to string and parse as JSON
    raw_str = str(raw_result)
    try:
        parsed = json.loads(raw_str)
    except (json.JSONDecodeError, TypeError):
        parsed = raw_result

    # Recursively search for 'test_result' key in the parsed structure
    def find_test_result(obj):
        if isinstance(obj, dict):
            if "test_result" in obj:
                return obj["test_result"]
            for v in obj.values():
                result = find_test_result(v)
                if result is not None:
                    return result
        elif isinstance(obj, list):
            for item in obj:
                result = find_test_result(item)
                if result is not None:
                    return result
        return None

    val = find_test_result(parsed)
    if val is not None:
        return float(val)

    raise ValueError(f"Could not find {value_name} for patient {patient_id}. Raw: {raw_str}")


def calculate_nlr(anc: float, alc: float) -> dict:
    """Calculate the Neutrophil-Lymphocyte Ratio."""
    if alc == 0:
        raise ValueError("Absolute Lymphocyte Count cannot be zero (division by zero).")

    nlr = anc / alc

    # Interpretation based on adult reference ranges
    if nlr < 2.0:
        interpretation = "Normal NLR - Low inflammatory state."
    elif nlr < 3.0:
        interpretation = "Mildly elevated NLR - Borderline inflammation."
    elif nlr < 5.0:
        interpretation = "Moderately elevated NLR - Significant inflammatory response."
    elif nlr < 10.0:
        interpretation = "Severely elevated NLR - Strong systemic inflammatory response, concerning for severe sepsis or critical illness."
    else:
        interpretation = "Very severely elevated NLR - Marked systemic inflammatory response consistent with severe sepsis/septic shock and high risk of poor outcomes."

    return {
        "absolute_neutrophil_count": anc,
        "absolute_lymphocyte_count": alc,
        "nlr": round(nlr, 2),
        "interpretation": interpretation
    }


async def main_async(patient_id: str):
    """Main async function to compute NLR for a given patient."""
    result_anc, result_alc = await get_lab_values(patient_id)

    # Parse ANC result
    anc = extract_test_result(result_anc, patient_id, "Absolute Neutrophil Count")

    # Parse ALC result
    alc = extract_test_result(result_alc, patient_id, "Absolute Lymphocyte Count")

    # Calculate NLR
    result = calculate_nlr(anc, alc)

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Neutrophil-Lymphocyte Ratio (NLR) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID to calculate NLR for")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))