import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the MCP SQL execution result and return the list of row dicts."""
    try:
        data = json.loads(raw_result)
    except (json.JSONDecodeError, TypeError):
        return []
    if isinstance(data, list) and len(data) > 0:
        inner = data[0].get("result", [])
        # Handle case where result is a string (e.g., "Query executed successfully. No results returned.")
        if isinstance(inner, list):
            return inner if inner else []
        return []
    return []


async def main():
    parser = argparse.ArgumentParser(description='Warfarin Bleeding Risk - Elderly Calculator')
    parser.add_argument('--patient_id', required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Get patient demographics (gender)
    result_pi = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}' LIMIT 1;"}
    )
    pi_rows = parse_sql_result(result_pi)
    gender = pi_rows[0]["gender"] if pi_rows else None

    # 2. Get diagnostic records for comorbidities
    result_diag = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true;"}
    )
    diag_rows = parse_sql_result(result_diag)
    diag_names = [d["diagnosis_name"].lower() for d in diag_rows]

    # Determine diabetes
    diabetes = any("diabetes" in d for d in diag_names)

    # Determine remote bleeding event (>90 days prior)
    remote_bleeding = any("remote bleeding" in d or "history of bleeding" in d for d in diag_names)

    # Determine recent bleeding event (within 90 days)
    recent_bleeding = any("recent bleeding" in d or "acute bleeding" in d or "active bleeding" in d for d in diag_names)

    # Determine alcohol or drug abuse
    alcohol_drug_abuse = any("alcohol" in d or "drug abuse" in d or "substance abuse" in d for d in diag_names)

    # 3. Get hematocrit from laboratory results
    result_lab = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT test_result FROM laboratory_result WHERE patient_id = '{patient_id}' AND (test_item_name ILIKE '%hematocrit%' OR test_item_name ILIKE '%hct%') ORDER BY report_time DESC LIMIT 1;"}
    )
    lab_rows = parse_sql_result(result_lab)
    hct_value = float(lab_rows[0]["test_result"]) if lab_rows else None
    anemia_hct_under_30 = hct_value is not None and hct_value < 30

    # 4. Get medication orders for antiplatelet use
    result_med = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT order_name FROM order_inpatient WHERE patient_id = '{patient_id}' AND (order_name ILIKE '%aspirin%' OR order_name ILIKE '%clopidogrel%' OR order_name ILIKE '%ticagrelor%' OR order_name ILIKE '%prasugrel%' OR order_name ILIKE '%dipyridamole%') AND is_valid = true;"}
    )
    med_rows = parse_sql_result(result_med)
    concurrent_antiplatelet = len(med_rows) > 0

    # 5. Get age from visit_inpatient (uses patient_age column)
    age = None
    result_visit = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT patient_age FROM visit_inpatient WHERE patient_id = '{patient_id}' LIMIT 1;"}
    )
    visit_rows = parse_sql_result(result_visit)
    if visit_rows and visit_rows[0].get("patient_age") is not None:
        age = int(visit_rows[0]["patient_age"])

    # 6. Calculate Warfarin Bleeding Risk Score
    score = 0
    details = []

    # Age >75: +1
    if age is not None and age > 75:
        score += 1
        details.append(f"Age >75 ({age}): +1")
    else:
        details.append(f"Age <=75 ({age if age else 'unknown'}): +0")

    # Female gender: +1
    if gender and gender.lower() == "female":
        score += 1
        details.append("Female gender: +1")
    else:
        details.append("Male gender: +0")

    # Remote bleeding event: +1
    if remote_bleeding:
        score += 1
        details.append("Remote bleeding event: +1")
    else:
        details.append("No remote bleeding event: +0")

    # Recent bleeding event: +2
    if recent_bleeding:
        score += 2
        details.append("Recent bleeding event: +2")
    else:
        details.append("No recent bleeding event: +0")

    # Alcohol or drug abuse: +1
    if alcohol_drug_abuse:
        score += 1
        details.append("Alcohol/drug abuse: +1")
    else:
        details.append("No alcohol/drug abuse: +0")

    # Diabetes: +1
    if diabetes:
        score += 1
        details.append("Diabetes: +1")
    else:
        details.append("No diabetes: +0")

    # Anemia (Hct <30%): +1
    if anemia_hct_under_30:
        score += 1
        details.append(f"Anemia (Hct <30%, value={hct_value}%): +1")
    else:
        hct_str = f"{hct_value}%" if hct_value is not None else "unknown"
        details.append(f"No anemia (Hct={hct_str}): +0")

    # Concurrent antiplatelet use: +1
    if concurrent_antiplatelet:
        score += 1
        details.append("Concurrent antiplatelet use (aspirin): +1")
    else:
        details.append("No concurrent antiplatelet use: +0")

    # 7. Determine risk category
    if score >= 3:
        risk_category = "High"
    elif score == 2:
        risk_category = "Moderate"
    else:
        risk_category = "Low"

    # 8. Output results
    print("=" * 60)
    print("Warfarin Bleeding Risk - Elderly")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age}")
    print(f"Gender: {gender}")
    print(f"Hematocrit: {hct_value}%" if hct_value is not None else "Hematocrit: unknown")
    print("-" * 40)
    print("Scoring Breakdown:")
    for d in details:
        print(f"  {d}")
    print("-" * 40)
    print(f"Total Score: {score}")
    print(f"90-Day Bleeding Risk Category: {risk_category}")
    print("=" * 60)
    print()
    print("Interpretation:")
    if risk_category == "Low":
        print("  Score 0-1: Low 90-day bleeding risk")
    elif risk_category == "Moderate":
        print("  Score 2: Moderate 90-day bleeding risk")
    else:
        print("  Score >=3: High 90-day bleeding risk")
    print()
    print("Major bleeding defined as hospital admission for GI hemorrhage or intracranial hemorrhage.")
    print()
    print("Reference: Shireman TI et al. Chest 2006;130(5):1390-1396.")

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())