#!/usr/bin/env python3
"""
Modified Asthma Predictive Index (mAPI) Calculator

Predicts risk of persistent asthma in young children (<=3 years)
with recurrent wheezing (>=4 episodes) based on major and minor atopic criteria.

mAPI Positive: >=1 major criterion AND >=2 minor criteria
"""

import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse the MCP manager result and return the list of data rows.
    
    The MCP manager returns a JSON string like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}]}]
    
    We need to extract the rows from the nested 'result' key.
    """
    if result is None:
        return []
    if isinstance(result, str):
        parsed = json.loads(result)
    elif isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            parsed = json.loads(inner) if isinstance(inner, str) else inner
        else:
            parsed = [result]
    elif isinstance(result, list):
        parsed = result
    else:
        return []

    rows = []
    for item in parsed:
        if isinstance(item, dict):
            if "result" in item:
                # This is a sql_id/result wrapper
                inner_rows = item["result"]
                if isinstance(inner_rows, list):
                    rows.extend(inner_rows)
                elif isinstance(inner_rows, dict):
                    rows.append(inner_rows)
            else:
                # This is already a data row
                rows.append(item)
    return rows


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required data from EHR for mAPI calculation."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "parental_asthma": False,
        "atopic_dermatitis": False,
        "aeroallergen_sensitization": False,
        "wheezing_apart_from_colds": False,
        "eosinophils_gte_4_percent": False,
        "allergic_rhinitis": False,
        "food_allergen_sensitization": False,
        "eosinophils_percent": None,
        "details": {}
    }

    # 1. Query admission_record for family history, past medical history, personal history
    sql_admission = f"""
    SELECT family_history, past_medical_history, personal_history, present_illness, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC LIMIT 5
    """

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admission}
    )

    admission_rows = parse_mcp_result(result_admission)

    for row in admission_rows:
        # Check family_history for parental asthma
        family_hx = (row.get("family_history") or "").lower()
        if "asthma" in family_hx and ("father" in family_hx or "mother" in family_hx or "parent" in family_hx):
            data["parental_asthma"] = True
            data["details"]["parental_asthma_source"] = row.get("family_history", "")

        # Check past_medical_history for atopic dermatitis
        past_hx = (row.get("past_medical_history") or "").lower()
        if "atopic dermatitis" in past_hx or "eczema" in past_hx:
            data["atopic_dermatitis"] = True
            data["details"]["atopic_dermatitis_source"] = row.get("past_medical_history", "")

        # Check for aeroallergen sensitization in past medical history
        if "aeroallergen" in past_hx and ("positive" in past_hx or "sensitiz" in past_hx):
            data["aeroallergen_sensitization"] = True
        if "no aeroallergen" in past_hx or "no documented aeroallergen" in past_hx:
            data["aeroallergen_sensitization"] = False

        # Check for allergic rhinitis
        if "allergic rhinitis" in past_hx:
            data["allergic_rhinitis"] = True

        # Check for food allergen sensitization
        if "ige" in past_hx and ("egg" in past_hx or "milk" in past_hx or "peanut" in past_hx or "food allerg" in past_hx):
            data["food_allergen_sensitization"] = True
            data["details"]["food_allergen_source"] = row.get("past_medical_history", "")

        # Check for wheezing apart from colds
        personal_hx = (row.get("personal_history") or "").lower()
        present_illness = (row.get("present_illness") or "").lower()
        doc_content = (row.get("document_content") or "").lower()
        combined = personal_hx + " " + present_illness + " " + doc_content
        if ("exercise" in combined or "smoke" in combined or "allergen" in combined) and ("trigger" in combined or "wheeze" in combined or "episode" in combined):
            data["wheezing_apart_from_colds"] = True
            data["details"]["wheezing_apart_from_colds_source"] = "Triggers identified: exercise and/or smoke exposure"

    # 2. Query diagnostic_record for diagnoses
    sql_diag = f"""
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time DESC LIMIT 30
    """

    result_diag = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_diag}
    )

    diag_rows = parse_mcp_result(result_diag)

    for row in diag_rows:
        diag_name = (row.get("diagnosis_name") or "").lower()
        if "atopic dermatitis" in diag_name or "eczema" in diag_name:
            data["atopic_dermatitis"] = True
        if "allergic rhinitis" in diag_name:
            data["allergic_rhinitis"] = True
        if "food allerg" in diag_name and "egg" in diag_name:
            data["food_allergen_sensitization"] = True
        if "asthma" in diag_name and ("family" in diag_name or "parent" in diag_name or "father" in diag_name or "mother" in diag_name):
            data["parental_asthma"] = True

    # 3. Query laboratory_result for eosinophils
    sql_lab = f"""
    SELECT test_item_name, test_result, unit, normal_high, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    AND (test_item_name ILIKE '%eosinoph%')
    ORDER BY report_time DESC LIMIT 10
    """

    result_lab = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_lab}
    )

    lab_rows = parse_mcp_result(result_lab)

    for row in lab_rows:
        test_name = (row.get("test_item_name") or "").lower()
        test_result = row.get("test_result", "")
        unit = (row.get("unit") or "").lower()
        abnormal_flag = (row.get("abnormal_flag") or "").upper()

        if "percent" in test_name or "%" in unit:
            try:
                eos_percent = float(test_result)
                data["eosinophils_percent"] = eos_percent
                if eos_percent >= 4.0:
                    data["eosinophils_gte_4_percent"] = True
            except (ValueError, TypeError):
                pass

    await manager.cleanup()
    return data


def calculate_mapi(data: dict) -> dict:
    """Calculate the Modified Asthma Predictive Index."""

    # Major Criteria
    major_criteria = {
        "Parental physician-diagnosed asthma": data["parental_asthma"],
        "Physician-diagnosed atopic dermatitis": data["atopic_dermatitis"],
        "Aeroallergen sensitization (>=1 positive)": data["aeroallergen_sensitization"]
    }

    # Minor Criteria
    minor_criteria = {
        "Wheezing apart from colds": data["wheezing_apart_from_colds"],
        "Eosinophils >= 4%": data["eosinophils_gte_4_percent"],
        "Physician-diagnosed allergic rhinitis": data["allergic_rhinitis"],
        "Food allergen sensitization (>=1 positive)": data["food_allergen_sensitization"]
    }

    major_count = sum(1 for v in major_criteria.values() if v)
    minor_count = sum(1 for v in minor_criteria.values() if v)

    # mAPI Positive: >=1 major AND >=2 minor
    mapi_positive = major_count >= 1 and minor_count >= 2

    result = {
        "major_criteria": major_criteria,
        "major_criteria_count": major_count,
        "minor_criteria": minor_criteria,
        "minor_criteria_count": minor_count,
        "mapi_result": "POSITIVE" if mapi_positive else "NEGATIVE",
        "interpretation": (
            "High risk for persistent asthma. Strong consideration for initiating daily inhaled corticosteroid controller therapy."
            if mapi_positive
            else "Lower risk of persistent asthma; episodic viral wheeze pattern more likely. Conservative episodic management may be appropriate with close follow-up."
        ),
        "eosinophils_percent": data.get("eosinophils_percent")
    }

    return result


async def main(patient_id: str):
    """Main function to run mAPI calculation."""
    data = await fetch_patient_data(patient_id)
    result = calculate_mapi(data)

    print("=" * 60)
    print("Modified Asthma Predictive Index (mAPI)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Major Criteria (need >=1) ---")
    for criterion, met in result["major_criteria"].items():
        status = "✓ MET" if met else "✗ Not met"
        print(f"  {status} — {criterion}")
    print(f"  Major criteria count: {result['major_criteria_count']}/3")
    print()
    print("--- Minor Criteria (need >=2) ---")
    for criterion, met in result["minor_criteria"].items():
        status = "✓ MET" if met else "✗ Not met"
        print(f"  {status} — {criterion}")
    if result["eosinophils_percent"] is not None:
        print(f"  (Eosinophils: {result['eosinophils_percent']}%)")
    print(f"  Minor criteria count: {result['minor_criteria_count']}/4")
    print()
    print("--- Result ---")
    print(f"  mAPI: {result['mapi_result']}")
    print(f"  Interpretation: {result['interpretation']}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Modified Asthma Predictive Index (mAPI) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))