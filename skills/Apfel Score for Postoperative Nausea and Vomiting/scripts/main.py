#!/usr/bin/env python3
"""
Apfel Score for Postoperative Nausea and Vomiting (PONV) Calculator

Calculates the Apfel risk score based on four independent risk factors:
1. Female gender
2. Non-smoker status
3. History of PONV or motion sickness
4. Postoperative opioid use

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    rows = []
    try:
        # Parse the result - handle various MCP response formats
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result

        # Format: [{"sql_id": 0, "result": [...rows...]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                inner = first_item["result"]
                if isinstance(inner, str):
                    rows = json.loads(inner)
                elif isinstance(inner, list):
                    rows = inner
            elif isinstance(first_item, dict):
                rows = parsed
            else:
                rows = parsed
        elif isinstance(parsed, dict):
            if "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, str):
                    rows = json.loads(inner)
                elif isinstance(inner, list):
                    if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                        inner2 = inner[0]["result"]
                        if isinstance(inner2, str):
                            rows = json.loads(inner2)
                        else:
                            rows = inner2
                    else:
                        rows = inner
            else:
                rows = [parsed]
        else:
            rows = parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError, KeyError, IndexError) as e:
        print(f"DEBUG: Error parsing SQL result: {e}", file=sys.stderr)
        print(f"DEBUG: Raw result type: {type(result)}", file=sys.stderr)
        print(f"DEBUG: Raw result preview: {str(result)[:500]}", file=sys.stderr)
        rows = []
    return rows


async def get_patient_gender(manager: MCPManager, patient_id: str) -> tuple:
    """Get patient gender and name."""
    query = f"""
    SELECT patient_id, patient_name, gender
    FROM patient_information
    WHERE patient_id = '{patient_id}' AND is_valid = true
    LIMIT 1;
    """
    rows = await execute_sql(manager, query)
    if rows and len(rows) > 0:
        row = rows[0]
        if isinstance(row, dict):
            return row.get("gender", ""), row.get("patient_name", "")
        return row[2], row[1]
    return "", ""


async def get_smoking_status(manager: MCPManager, patient_id: str) -> bool:
    """Check if patient is a non-smoker from personal history."""
    query = f"""
    SELECT personal_history
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC
    LIMIT 1;
    """
    rows = await execute_sql(manager, query)
    if rows and len(rows) > 0:
        row = rows[0]
        history = row.get("personal_history", "") if isinstance(row, dict) else row[0]
        history_lower = (history or "").lower()
        nonsmoker_keywords = ["nonsmoker", "non-smoker", "no smoking", "does not smoke", "denies smoking", "never smoked", "never smok"]
        smoker_keywords = ["current smoker", "smokes ", "smoking ", "pack-year", "pack year", "cigarettes"]

        is_smoker = any(kw in history_lower for kw in smoker_keywords)
        is_nonsmoker = any(kw in history_lower for kw in nonsmoker_keywords)

        if is_smoker:
            return False
        if is_nonsmoker:
            return True
    return False


async def get_ponv_history(manager: MCPManager, patient_id: str) -> bool:
    """Check if patient has history of PONV or motion sickness."""
    query = f"""
    SELECT chief_complaints, present_illness, past_medical_history, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC
    LIMIT 1;
    """
    rows = await execute_sql(manager, query)
    if rows and len(rows) > 0:
        row = rows[0]
        if isinstance(row, dict):
            combined_text = " ".join([
                row.get("chief_complaints", "") or "",
                row.get("present_illness", "") or "",
                row.get("past_medical_history", "") or "",
                row.get("admission_diagnosis", "") or ""
            ]).lower()
        else:
            combined_text = " ".join([str(v) for v in row if v]).lower()

        ponv_keywords = ["ponv", "postoperative nausea", "post-operative nausea",
                        "nausea and vomiting", "vomiting after anesthesia",
                        "vomiting after surgery", "motion sickness",
                        "seasick", "airsick", "carsick"]
        return any(kw in combined_text for kw in ponv_keywords)
    return False


async def get_postop_opioid_use(manager: MCPManager, patient_id: str) -> bool:
    """Check if patient has postoperative opioid orders."""
    opioid_keywords = ["morphine", "fentanyl", "oxycodone", "hydromorphone",
                       "codeine", "tramadol", "meperidine", "demerol",
                       "sufentanil", "remifentanil", "hydrocodone",
                       "dilaudid", "percocet", "vicodin", "norco"]

    like_clauses = " OR ".join([f"LOWER(order_name) LIKE '%{kw}%'" for kw in opioid_keywords])

    query = f"""
    SELECT order_name, drug_flag
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND drug_flag = '1'
      AND ({like_clauses});
    """
    rows = await execute_sql(manager, query)
    return len(rows) > 0


async def calculate_apfel_score(patient_id: str) -> dict:
    """Calculate the Apfel Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        gender, patient_name = await get_patient_gender(manager, patient_id)
        is_non_smoker = await get_smoking_status(manager, patient_id)
        has_ponv_history = await get_ponv_history(manager, patient_id)
        has_postop_opioid = await get_postop_opioid_use(manager, patient_id)

        risk_factors = {
            "female_gender": {
                "present": gender.lower() == "female" if gender else False,
                "description": "Female gender"
            },
            "non_smoker": {
                "present": is_non_smoker,
                "description": "Non-smoker"
            },
            "ponv_motion_sickness_history": {
                "present": has_ponv_history,
                "description": "History of PONV or motion sickness"
            },
            "postoperative_opioid_use": {
                "present": has_postop_opioid,
                "description": "Postoperative opioid use"
            }
        }

        score = sum(1 for rf in risk_factors.values() if rf["present"])

        risk_interpretation = {
            0: {"risk_level": "Low", "ponv_incidence": "~10%", "recommendation": "No routine prophylaxis needed; rescue antiemetic if needed"},
            1: {"risk_level": "Low-Moderate", "ponv_incidence": "~21%", "recommendation": "Consider single-agent prophylaxis (e.g., ondansetron 4mg IV)"},
            2: {"risk_level": "Moderate", "ponv_incidence": "~39%", "recommendation": "Single-agent or dual-agent prophylaxis (e.g., ondansetron + dexamethasone)"},
            3: {"risk_level": "High", "ponv_incidence": "~61%", "recommendation": "Multimodal prophylaxis (2-3 antiemetics from different classes) + consider TIVA instead of volatile anesthetics"},
            4: {"risk_level": "Very High", "ponv_incidence": "~79%", "recommendation": "Multimodal prophylaxis (3+ antiemetics) + TIVA + scopolamine patch + minimize postoperative opioids"},
        }

        interpretation = risk_interpretation.get(score, risk_interpretation[4])

        result = {
            "patient_id": patient_id,
            "patient_name": patient_name,
            "gender": gender,
            "risk_factors": risk_factors,
            "apfel_score": score,
            "risk_level": interpretation["risk_level"],
            "estimated_ponv_incidence": interpretation["ponv_incidence"],
            "prophylaxis_recommendation": interpretation["recommendation"]
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Apfel Score for Postoperative Nausea and Vomiting"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_apfel_score(args.patient_id))

    print("=" * 70)
    print("APFEL SCORE FOR POSTOPERATIVE NAUSEA AND VOMITING")
    print("=" * 70)
    print(f"\nPatient: {result['patient_name']} (ID: {result['patient_id']})")
    print(f"Gender: {result['gender']}")
    print(f"\n--- Risk Factors ---")
    for key, rf in result["risk_factors"].items():
        status = "YES (+1)" if rf["present"] else "No (0)"
        print(f"  {rf['description']}: {status}")
    print(f"\n--- Result ---")
    print(f"Apfel Score: {result['apfel_score']} / 4")
    print(f"Risk Level: {result['risk_level']}")
    print(f"Estimated PONV Incidence: {result['estimated_ponv_incidence']}")
    print(f"\n--- Prophylaxis Recommendation ---")
    print(f"{result['prophylaxis_recommendation']}")
    print("=" * 70)

    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
