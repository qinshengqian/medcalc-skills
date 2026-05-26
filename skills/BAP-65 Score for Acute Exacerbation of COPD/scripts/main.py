import argparse
import asyncio
import json
import os
from datetime import datetime

from mymcp.manager import MCPManager


def parse_result(raw_data):
    """Parse raw data from manager.execute() which may be a string or dict.
    
    MCP tool returns format like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}]}]
    """
    parsed = raw_data
    if isinstance(raw_data, str):
        parsed = json.loads(raw_data)
    
    # Handle the MCP response format: list of dicts with 'sql_id' and 'result' keys
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    
    # Handle dict with 'result' key
    if isinstance(parsed, dict) and "result" in parsed:
        result_val = parsed["result"]
        if isinstance(result_val, str):
            return json.loads(result_val)
        return result_val
    
    # Already the data rows
    return parsed


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR database for BAP-65 Score components."""

    # Get BUN from laboratory_result
    bun_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                  AND (test_item_name ILIKE '%BUN%' OR test_item_name ILIKE '%urea%' OR test_item_name ILIKE '%尿素%')
                ORDER BY report_time DESC
                LIMIT 1
            """
        }
    )

    # Get pulse/heart rate from vital_signs
    pulse_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT pulse, heart_rate
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                  AND (pulse IS NOT NULL OR heart_rate IS NOT NULL)
                ORDER BY measure_time DESC
                LIMIT 1
            """
        }
    )

    # Get mental status from admission_record
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT present_illness, physical_examination, chief_complaints
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                LIMIT 1
            """
        }
    )

    # Get age from patient_information (birth_date)
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT birth_date
                FROM patient_information
                WHERE patient_id = '{patient_id}'
                LIMIT 1
            """
        }
    )

    return {
        "bun_raw": bun_result,
        "pulse_raw": pulse_result,
        "admission_raw": admission_result,
        "age_raw": age_result,
    }


def parse_bun(raw_data) -> float:
    """Parse BUN value from query result."""
    results = parse_result(raw_data)
    if results and len(results) > 0:
        try:
            return float(results[0]["test_result"])
        except (ValueError, KeyError, TypeError):
            pass
    return None


def parse_pulse(raw_data) -> int:
    """Parse pulse/heart rate value from query result."""
    results = parse_result(raw_data)
    if results and len(results) > 0:
        row = results[0]
        for key in ["pulse", "heart_rate"]:
            val = row.get(key)
            if val is not None:
                try:
                    return int(float(val))
                except (ValueError, TypeError):
                    pass
    return None


def parse_age(raw_data) -> int:
    """Parse age from birth_date."""
    results = parse_result(raw_data)
    if results and len(results) > 0:
        birth_date = results[0].get("birth_date")
        if birth_date:
            try:
                bd = datetime.strptime(birth_date, "%Y-%m-%d")
                age = (datetime.now() - bd).days // 365
                return age
            except (ValueError, TypeError):
                pass
    return None


def parse_age_from_text(raw_data) -> int:
    """Parse age from admission record text (e.g., '67-year-old male')."""
    import re
    results = parse_result(raw_data)
    if results and len(results) > 0:
        for field in ["present_illness", "chief_complaints", "physical_examination"]:
            text = results[0].get(field, "")
            if text:
                match = re.search(r'(\d{1,3})[-\s]year[-\s]old', text, re.IGNORECASE)
                if match:
                    return int(match.group(1))
    return None


def parse_altered_mental_status(raw_data) -> bool:
    """Parse mental status from admission record text."""
    import re
    results = parse_result(raw_data)
    if results and len(results) > 0:
        combined_text = " ".join([
            results[0].get("present_illness", ""),
            results[0].get("physical_examination", ""),
            results[0].get("chief_complaints", "")
        ]).lower()

        # Check for explicit indication of normal mental status first (negation patterns)
        normal_keywords = ["alert and oriented", "oriented", "conscious", "awake and alert",
                          "normal mental status"]
        for keyword in normal_keywords:
            if keyword in combined_text:
                return False

        # Check for negation of altered mental status (e.g., "no altered mental status")
        negation_patterns = [r"no\s+altered\s+mental\s+status", r"without\s+altered\s+mental\s+status",
                            r"denies\s+altered\s+mental\s+status", r"no\s+change\s+in\s+mental\s+status",
                            r"without\s+change\s+in\s+mental\s+status"]
        for pattern in negation_patterns:
            if re.search(pattern, combined_text):
                return False

        # Check for keywords indicating altered mental status (only if not negated)
        altered_keywords = ["altered mental status", "confusion", "lethargic", "lethargy",
                           "disoriented", "disorientation", "coma", "somnolent", "somnolence",
                           "obtunded", "stupor", "decreased level of consciousness",
                           "change in mental status", "encephalopathy", "delirium"]
        for keyword in altered_keywords:
            if keyword in combined_text:
                return True

    return False  # Default to no altered mental status if unclear


def calculate_bap65(bun: float, altered_mental_status: bool, pulse: int, age: int) -> dict:
    """Calculate BAP-65 Score."""
    score = 0

    # B - BUN > 30 mg/dL
    bun_elevated = bun is not None and bun > 30
    if bun_elevated:
        score += 1

    # A - Altered Mental Status
    if altered_mental_status:
        score += 1

    # P-65 - Pulse > 109 AND Age > 65
    pulse_elevated = pulse is not None and pulse > 109
    age_older = age is not None and age > 65
    p65 = pulse_elevated and age_older
    if p65:
        score += 1

    # Interpretation
    mortality_map = {
        0: {"risk_category": "Low", "mortality_rate": "~1.3%", "recommendation": "Ward bed appropriate"},
        1: {"risk_category": "Moderate", "mortality_rate": "~2.6%", "recommendation": "Consider monitored bed"},
        2: {"risk_category": "High", "mortality_rate": "~6.5%", "recommendation": "Monitored bed recommended"},
        3: {"risk_category": "Very High", "mortality_rate": "~14.4%", "recommendation": "ICU admission strongly recommended"},
    }

    interpretation = mortality_map.get(score, {"risk_category": "Unknown", "mortality_rate": "N/A", "recommendation": "N/A"})

    return {
        "score": score,
        "components": {
            "B_BUN_elevated": bun_elevated,
            "B_BUN_value": bun,
            "A_altered_mental_status": altered_mental_status,
            "P65_pulse_elevated": pulse_elevated,
            "P65_pulse_value": pulse,
            "P65_age_older_than_65": age_older,
            "P65_age_value": age,
            "P65_present": p65,
        },
        "interpretation": interpretation,
    }


async def main():
    parser = argparse.ArgumentParser(description="BAP-65 Score Calculator for Acute COPD Exacerbation")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        raw_data = await get_patient_data(args.patient_id, manager)

        # Parse individual components
        bun = parse_bun(raw_data["bun_raw"])
        pulse = parse_pulse(raw_data["pulse_raw"])
        age = parse_age(raw_data["age_raw"])
        if age is None:
            age = parse_age_from_text(raw_data["admission_raw"])
        altered_mental_status = parse_altered_mental_status(raw_data["admission_raw"])

        # Calculate BAP-65 Score
        result = calculate_bap65(bun, altered_mental_status, pulse, age)

        # Print results
        print("=" * 60)
        print("BAP-65 Score for Acute Exacerbation of COPD")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print(f"\nComponents:")
        print(f"  B - BUN: {bun} mg/dL (> 30? {'Yes' if result['components']['B_BUN_elevated'] else 'No'})")
        print(f"  A - Altered Mental Status: {'Yes' if result['components']['A_altered_mental_status'] else 'No'}")
        print(f"  P-65 - Pulse > 109 AND Age > 65: Pulse={pulse}, Age={age} ({'Yes' if result['components']['P65_present'] else 'No'})")
        print(f"\nTotal BAP-65 Score: {result['score']}")
        print(f"\nInterpretation:")
        print(f"  Risk Category: {result['interpretation']['risk_category']}")
        print(f"  In-Hospital Mortality Rate: {result['interpretation']['mortality_rate']}")
        print(f"  Bed Recommendation: {result['interpretation']['recommendation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
