import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve relevant clinical data from EHR for Attia Criteria calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination report for clinical findings
    sql_query = f"""
    SELECT 
        e.exam_findings,
        e.intact_exam_report,
        e.medical_history,
        e.clinic_diag_name,
        e.exam_conclusion
    FROM examination_report e
    WHERE e.patient_id = '{patient_id}'
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    exam_data = json.loads(result) if isinstance(result, str) else result

    await manager.cleanup()
    return exam_data


def extract_attia_criteria(exam_data: list) -> dict:
    """Extract Attia criteria variables from examination report text."""
    criteria = {
        "scarlatiniform_rash": False,
        "cervical_lymphadenopathy": False,
        "tonsillar_swelling_or_exudate": False,
        "absence_of_coryza": False
    }

    # Combine all text fields for searching
    combined_text = ""
    for row in exam_data:
        for key in ["exam_findings", "intact_exam_report", "medical_history", "exam_conclusion"]:
            val = row.get(key, "") or ""
            combined_text += val + " "

    combined_text_lower = combined_text.lower()

    # 1. Scarlatiniform rash present
    # Check for presence of rash; absence keywords override
    rash_present = bool(re.search(r'\brash\b', combined_text_lower))
    rash_absent = bool(re.search(r'no rash|without rash|skin without rash|absence of rash|no.*rash', combined_text_lower))
    if rash_present and not rash_absent:
        criteria["scarlatiniform_rash"] = True

    # 2. Moderate to severe cervical lymphadenopathy
    # Look for cervical nodes/lymphadenopathy with tenderness or swelling
    cervical_adenopathy = bool(
        re.search(r'cervical.*(node|lymph|adenopath)|lymphadenopath|node.*tender|tender.*node|anterior cervical',
                  combined_text_lower)
    )
    if cervical_adenopathy:
        criteria["cervical_lymphadenopathy"] = True

    # 3. Moderate to severe tonsillar swelling or exudate
    tonsillar_finding = bool(
        re.search(r'tonsil.*(swell|enlarg|exudat|hypertroph)|exudat.*tonsil',
                  combined_text_lower)
    )
    if tonsillar_finding:
        criteria["tonsillar_swelling_or_exudate"] = True

    # 4. Absence of coryza
    # Coryza = rhinorrhea, runny nose, nasal congestion/discharge
    coryza_present = bool(
        re.search(r'rhinorrhea|runny nose|coryza|nasal congestion|nasal discharge',
                  combined_text_lower)
    )
    coryza_absent = bool(
        re.search(r'no rhinorrhea|without rhinorrhea|no.*congestion|denies.*rhinorrhea|no nasal|without congestion',
                  combined_text_lower)
    )
    if coryza_absent or (not coryza_present):
        criteria["absence_of_coryza"] = True
    if coryza_present and not coryza_absent:
        criteria["absence_of_coryza"] = False

    return criteria


def calculate_attia_score(criteria: dict) -> dict:
    """Calculate Attia score and determine risk category."""
    score = 0
    if criteria["scarlatiniform_rash"]:
        score += 1
    if criteria["cervical_lymphadenopathy"]:
        score += 1
    if criteria["tonsillar_swelling_or_exudate"]:
        score += 1
    if criteria["absence_of_coryza"]:
        score += 1

    if score == 0:
        risk_category = "Low"
        post_test_probability = 12.0
    elif 1 <= score <= 3:
        risk_category = "Intermediate"
        post_test_probability = 36.0
    else:  # score 4-5
        risk_category = "High"
        post_test_probability = 79.0

    return {
        "attia_score": score,
        "risk_category": risk_category,
        "post_test_probability": post_test_probability,
        "criteria_details": criteria
    }


async def main(patient_id: str):
    """Main function to compute Attia Criteria for a given patient."""
    # Step 1: Get patient data from EHR
    exam_data = await get_patient_data(patient_id)

    # Handle the SQL result format
    rows = []
    if isinstance(exam_data, list) and len(exam_data) > 0:
        first_item = exam_data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            result_val = first_item["result"]
            if isinstance(result_val, str):
                rows = json.loads(result_val)
            elif isinstance(result_val, list):
                rows = result_val
            else:
                rows = []
        else:
            rows = exam_data

    # Step 2: Extract Attia criteria from clinical text
    criteria = extract_attia_criteria(rows)

    # Step 3: Calculate score and risk
    result = calculate_attia_score(criteria)

    # Step 4: Output results
    print(f"Patient ID: {patient_id}")
    print(f"\nAttia Criteria Assessment:")
    print(f"  - Scarlatiniform rash present: {'Yes' if criteria['scarlatiniform_rash'] else 'No'}")
    print(f"  - Moderate/severe cervical lymphadenopathy: {'Yes' if criteria['cervical_lymphadenopathy'] else 'No'}")
    print(f"  - Moderate/severe tonsillar swelling or exudate: {'Yes' if criteria['tonsillar_swelling_or_exudate'] else 'No'}")
    print(f"  - Absence of coryza: {'Yes' if criteria['absence_of_coryza'] else 'No'}")
    print(f"\nAttia Score: {result['attia_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Post-test Probability of GABHS: {result['post_test_probability']}%")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Attia Criteria for Evaluation of Pharyngitis")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))