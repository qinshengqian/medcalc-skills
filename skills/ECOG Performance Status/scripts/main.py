#!/usr/bin/env python3
"""
ECOG Performance Status Calculator

Assesses a patient's level of functioning using the Eastern Cooperative
Oncology Group (ECOG) scale based on clinical documentation in the EHR.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient clinical data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission records for clinical notes
    sql = f"""
    SELECT 
        patient_id,
        visit_id,
        chief_complaints,
        present_illness,
        document_content,
        physical_examination,
        admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' 
      AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()
    return result


def extract_functional_indicators(clinical_text: str) -> dict:
    """Extract key functional status indicators from clinical text."""
    text = clinical_text.lower() if clinical_text else ""
    
    indicators = {
        "fully_active": False,
        "no_restrictions": False,
        "ambulatory": False,
        "independent_adl": False,
        "can_work_light": False,
        "cannot_work": False,
        "up_more_than_50_percent": False,
        "up_less_than_50_percent": False,
        "bed_or_chair_more_than_50": False,
        "limited_self_care": False,
        "completely_disabled": False,
        "no_self_care": False,
        "symptomatic": False,
        "bed_bound": False,
    }

    if not text:
        return indicators

    # Check for ambulation
    if re.search(r"ambulat|walks?|walks? independently|mobile|ambulates", text):
        indicators["ambulatory"] = True

    # Check for independence with ADLs
    if re.search(r"independent.{0,30}(activities?|adl|daily|self.care)|self.care|capable of all self", text):
        indicators["independent_adl"] = True

    # Check for inability to work
    if re.search(r"unable to (carry out|perform|do).{0,20}work|cannot work|no work|unable to work", text):
        indicators["cannot_work"] = True

    # Check for light/sedentary work capability
    if re.search(r"light.{0,10}(work|activity|house)|sedentary|able to carry out work of a light", text):
        indicators["can_work_light"] = True

    # Check for time spent resting/bed
    if re.search(r"less than half.{0,20}(day|waking|resting)|up and about more than 50|more than 50%|spends? less than half", text):
        indicators["up_more_than_50_percent"] = True

    if re.search(r"more than half.{0,20}(day|waking|resting|bed|chair)|confined to bed or chair more than 50|less than 50%|spends? more than half", text):
        indicators["up_less_than_50_percent"] = True
        indicators["bed_or_chair_more_than_50"] = True

    # Check for limited self-care
    if re.search(r"limited self.care|capable of only limited", text):
        indicators["limited_self_care"] = True

    # Check for completely disabled
    if re.search(r"completely disabled|cannot carry on any self.care|totally confined|bedridden", text):
        indicators["completely_disabled"] = True
        indicators["no_self_care"] = True
        indicators["bed_bound"] = True

    # Check for symptomatic
    if re.search(r"symptomatic|fatigue|tired|malaise|weakness", text):
        indicators["symptomatic"] = True

    # Check for fully active / no restrictions
    if re.search(r"fully active|no restriction|normal activity|pre.disease performance", text):
        indicators["fully_active"] = True
        indicators["no_restrictions"] = True

    return indicators


def determine_ecog_score(indicators: dict, clinical_text: str) -> tuple:
    """
    Determine ECOG score based on extracted functional indicators.
    
    ECOG Scale:
    0 - Fully active, able to carry on all pre-disease performance without restriction
    1 - Restricted in physically strenuous activity but ambulatory and able to carry out 
        work of a light or sedentary nature
    2 - Ambulatory and capable of all self-care but unable to carry out any work activities;
        up and about more than 50% of waking hours
    3 - Capable of only limited self-care; confined to bed or chair more than 50% of waking hours
    4 - Completely disabled; cannot carry on any self-care; totally confined to bed or chair
    5 - Dead
    """
    text = clinical_text.lower() if clinical_text else ""
    
    # ECOG 5: Dead
    if re.search(r"\bdead\b|deceased|expired|pronounced", text):
        return 5, "Dead"
    
    # ECOG 4: Completely disabled; cannot carry on any self-care; totally confined to bed or chair
    if indicators["completely_disabled"] or indicators["no_self_care"] or indicators["bed_bound"]:
        return 4, "Completely disabled; cannot carry on any self-care; totally confined to bed or chair"
    
    # ECOG 3: Capable of only limited self-care; confined to bed or chair >50% of waking hours
    if indicators["limited_self_care"] or indicators["bed_or_chair_more_than_50"] or indicators["up_less_than_50_percent"]:
        return 3, "Capable of only limited self-care; confined to bed or chair more than 50% of waking hours"
    
    # ECOG 2: Ambulatory and capable of all self-care but unable to carry out any work;
    #          up and about more than 50% of waking hours
    if (indicators["ambulatory"] and indicators["independent_adl"] and 
            (indicators["cannot_work"] or indicators["symptomatic"]) and
            indicators["up_more_than_50_percent"]):
        return 2, "Ambulatory and capable of all self-care but unable to carry out any work activities; up and about more than 50% of waking hours"
    
    # Also ECOG 2: ambulatory, independent with ADLs, symptomatic, unable to work,
    # spends less than half the day resting (implies up >50%)
    if (indicators["ambulatory"] and indicators["independent_adl"] and
            indicators["symptomatic"] and indicators["up_more_than_50_percent"]):
        return 2, "Ambulatory and capable of all self-care but unable to carry out any work activities; up and about more than 50% of waking hours"
    
    # ECOG 1: Restricted in strenuous activity but ambulatory; can do light/sedentary work
    if indicators["can_work_light"] or (indicators["ambulatory"] and not indicators["cannot_work"]):
        return 1, "Restricted in physically strenuous activity but ambulatory and able to carry out work of a light or sedentary nature"
    
    # ECOG 0: Fully active
    if indicators["fully_active"] and indicators["no_restrictions"] and not indicators["symptomatic"]:
        return 0, "Fully active, able to carry on all pre-disease performance without restriction"
    
    # Default fallback based on available information
    # If ambulatory and independent but symptomatic → likely ECOG 2
    if indicators["ambulatory"] and indicators["independent_adl"] and indicators["symptomatic"]:
        return 2, "Ambulatory and capable of all self-care but unable to carry out any work activities; up and about more than 50% of waking hours"
    
    # If ambulatory but symptomatic without clear ADL independence → likely ECOG 1-2
    if indicators["ambulatory"] and indicators["symptomatic"]:
        return 2, "Ambulatory and capable of all self-care but unable to carry out any work activities; up and about more than 50% of waking hours"
    
    # If just ambulatory without symptoms → likely ECOG 1
    if indicators["ambulatory"]:
        return 1, "Restricted in physically strenuous activity but ambulatory and able to carry out work of a light or sedentary nature"
    
    # Insufficient data
    return -1, "Insufficient clinical data to determine ECOG Performance Status"


async def calculate_ecog(patient_id: str) -> dict:
    """Main calculation function for ECOG Performance Status."""
    
    # Get patient data
    raw_result = await get_patient_data(patient_id)
    
    # Parse the result - handle various MCP result formats
    parsed = raw_result
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return {"error": "Could not parse database result as JSON", "raw": str(raw_result)[:500]}
    
    # Extract records from the result structure
    # MCP format: [{"sql_id": 0, "result": [{...record...}]}]
    records = []
    
    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict):
                if "result" in item:
                    inner = item["result"]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except json.JSONDecodeError:
                            continue
                    if isinstance(inner, list):
                        records.extend(inner)
                else:
                    # The item itself might be a record
                    records.append(item)
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return {"error": "Could not parse inner result", "raw": str(inner)[:500]}
            if isinstance(inner, list):
                for item in inner:
                    if isinstance(item, dict) and "result" in item:
                        inner2 = item["result"]
                        if isinstance(inner2, list):
                            records.extend(inner2)
                        elif isinstance(inner2, dict):
                            records.append(inner2)
                    elif isinstance(item, dict):
                        records.append(item)
            elif isinstance(inner, dict):
                records.append(inner)
    
    if not records:
        return {"error": f"No admission records found for patient {patient_id}", "debug_raw_type": type(raw_result).__name__}
    
    # Combine all relevant clinical text
    combined_text = ""
    for record in records:
        for field in ["chief_complaints", "present_illness", "document_content", 
                      "physical_examination", "admission_diagnosis"]:
            value = record.get(field, "")
            if value:
                combined_text += " " + str(value)
    
    if not combined_text.strip():
        return {"error": f"No clinical text found for patient {patient_id}"}
    
    # Extract functional indicators
    indicators = extract_functional_indicators(combined_text)
    
    # Determine ECOG score
    ecog_score, ecog_description = determine_ecog_score(indicators, combined_text)
    
    # Build result
    result = {
        "patient_id": patient_id,
        "ecog_score": ecog_score,
        "ecog_description": ecog_description,
        "functional_indicators": indicators,
        "interpretation": interpret_ecog(ecog_score)
    }
    
    return result


def interpret_ecog(score: int) -> str:
    """Provide clinical interpretation of ECOG score."""
    interpretations = {
        0: "Good performance status. Patient is fully active and should tolerate standard treatment regimens well.",
        1: "Good performance status. Patient is ambulatory with only mild restrictions. Standard treatment regimens are appropriate.",
        2: "Intermediate performance status. Patient is ambulatory and independent but symptomatic. May still receive treatment but with closer monitoring; dose modifications may be considered depending on comorbidities.",
        3: "Poor performance status. Patient has limited self-care and is confined to bed/chair for most of the day. Treatment is typically palliative; dose-reduced regimens or best supportive care should be considered.",
        4: "Very poor performance status. Patient is completely disabled and bed/chair-bound. Palliative care or best supportive care is recommended.",
        5: "Deceased.",
        -1: "Unable to determine ECOG score from available clinical data. Manual assessment required."
    }
    return interpretations.get(score, "Unknown ECOG score")


def main():
    parser = argparse.ArgumentParser(
        description="Calculate ECOG Performance Status for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()
    
    result = asyncio.run(calculate_ecog(args.patient_id))
    
    # Output as JSON
    print(json.dumps(result, indent=2, ensure_ascii=False))
    
    # Return exit code based on success
    if "error" in result:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
