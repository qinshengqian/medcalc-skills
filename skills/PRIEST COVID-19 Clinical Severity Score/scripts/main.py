#!/usr/bin/env python3
"""
PRIEST COVID-19 Clinical Severity Score Calculator

Predicts adverse outcome in adults presenting to ED with suspected COVID-19.
Uses NEWS2 components plus age, sex, and performance status.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP SQL query result into a list of row dictionaries.

    The MCP response format may be:
    - [{"sql_id": 0, "result": [{"col1": val1, ...}, ...]}]
    - [{"col1": val1, ...}]
    - {"result": [{"col1": val1, ...}]}
    - {"content": [{"type": "text", "text": "..."}]}
    - JSON string versions of the above
    We need to unwrap to get the inner result list of row dicts.
    """
    if result is None:
        return []

    def _unwrap(obj):
        """Recursively unwrap nested result structures."""
        # Handle MCP content format: {"content": [{"type": "text", "text": "..."}]}
        if isinstance(obj, dict):
            if "content" in obj and isinstance(obj["content"], list):
                texts = []
                for item in obj["content"]:
                    if isinstance(item, dict) and "text" in item:
                        texts.append(item["text"])
                combined = " ".join(texts)
                try:
                    return _unwrap(json.loads(combined))
                except (json.JSONDecodeError, TypeError):
                    pass
            if "result" in obj:
                inner = obj["result"]
                if isinstance(inner, str):
                    try:
                        return _unwrap(json.loads(inner))
                    except (json.JSONDecodeError, TypeError):
                        return []
                return _unwrap(inner)
            return [obj]

        if isinstance(obj, list) and len(obj) > 0:
            # Check if list of {"sql_id": ..., "result": [...]}
            all_data = []
            for item in obj:
                if isinstance(item, dict):
                    if "result" in item:
                        inner = item["result"]
                        if isinstance(inner, list):
                            all_data.extend(inner)
                        elif isinstance(inner, str):
                            try:
                                parsed_inner = json.loads(inner)
                                if isinstance(parsed_inner, list):
                                    all_data.extend(parsed_inner)
                                else:
                                    all_data.append(parsed_inner)
                            except (json.JSONDecodeError, TypeError):
                                all_data.append({"raw": inner})
                        elif isinstance(inner, dict):
                            all_data.append(inner)
                        else:
                            all_data.append({"raw": str(inner)})
                    elif "content" in item:
                        unwrapped = _unwrap(item)
                        if isinstance(unwrapped, list):
                            all_data.extend(unwrapped)
                    else:
                        all_data.append(item)
                else:
                    all_data.append(item)
            return all_data if all_data else obj

        return obj if isinstance(obj, list) else []

    # Parse string to Python object if needed
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            match = re.search(r'\[.*\]', result, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                except json.JSONDecodeError:
                    return []
            else:
                return []

    return _unwrap(parsed)


def calculate_priest_score(
    sex: str,
    age: int,
    respiratory_rate: int,
    oxygen_saturation: int,
    heart_rate: int,
    systolic_bp: int,
    temperature: float,
    alertness: str,
    inspired_oxygen: str,
    performance_status: str,
) -> dict:
    """
    Calculate the PRIEST COVID-19 Clinical Severity Score.

    Returns a dict with total score and component breakdown.
    """
    score = 0
    breakdown = {}

    # 1. Sex
    if sex == "Male":
        breakdown["sex"] = {"value": sex, "points": 1}
        score += 1
    else:
        breakdown["sex"] = {"value": sex, "points": 0}

    # 2. Age
    if age >= 81:
        age_pts = 4
    elif 66 <= age <= 80:
        age_pts = 3
    elif 50 <= age <= 65:
        age_pts = 2
    else:
        age_pts = 0
    breakdown["age"] = {"value": age, "points": age_pts}
    score += age_pts

    # 3. Respiratory rate
    if respiratory_rate < 9:
        rr_pts = 3
    elif 9 <= respiratory_rate <= 11:
        rr_pts = 1
    elif 21 <= respiratory_rate <= 24:
        rr_pts = 2
    elif respiratory_rate > 24:
        rr_pts = 3
    else:
        rr_pts = 0
    breakdown["respiratory_rate"] = {"value": respiratory_rate, "points": rr_pts}
    score += rr_pts

    # 4. Oxygen saturation
    if oxygen_saturation > 95:
        spo2_pts = 0
    elif 94 <= oxygen_saturation <= 95:
        spo2_pts = 1
    elif 92 <= oxygen_saturation <= 93:
        spo2_pts = 2
    else:  # <92
        spo2_pts = 3
    breakdown["oxygen_saturation"] = {"value": oxygen_saturation, "points": spo2_pts}
    score += spo2_pts

    # 5. Heart rate
    if heart_rate < 41:
        hr_pts = 3
    elif 41 <= heart_rate <= 50:
        hr_pts = 1
    elif 51 <= heart_rate <= 90:
        hr_pts = 0
    elif 91 <= heart_rate <= 110:
        hr_pts = 1
    elif 111 <= heart_rate <= 130:
        hr_pts = 2
    else:  # >130
        hr_pts = 3
    breakdown["heart_rate"] = {"value": heart_rate, "points": hr_pts}
    score += hr_pts

    # 6. Systolic BP
    if systolic_bp < 91:
        sbp_pts = 3
    elif 91 <= systolic_bp <= 100:
        sbp_pts = 2
    elif 101 <= systolic_bp <= 110:
        sbp_pts = 1
    elif systolic_bp > 219:
        sbp_pts = 3
    else:
        sbp_pts = 0
    breakdown["systolic_bp"] = {"value": systolic_bp, "points": sbp_pts}
    score += sbp_pts

    # 7. Temperature
    if temperature < 35.1:
        temp_pts = 3
    elif 35.1 <= temperature <= 36.0:
        temp_pts = 1
    elif 38.1 <= temperature <= 39.0:
        temp_pts = 1
    elif temperature > 39.0:
        temp_pts = 2
    else:
        temp_pts = 0
    breakdown["temperature"] = {"value": temperature, "points": temp_pts}
    score += temp_pts

    # 8. Alertness
    if alertness == "Alert":
        alert_pts = 0
    else:
        alert_pts = 3
    breakdown["alertness"] = {"value": alertness, "points": alert_pts}
    score += alert_pts

    # 9. Inspired oxygen
    if inspired_oxygen == "Supplemental oxygen":
        o2_pts = 2
    else:
        o2_pts = 0
    breakdown["inspired_oxygen"] = {"value": inspired_oxygen, "points": o2_pts}
    score += o2_pts

    # 10. Performance status
    perf_map = {
        "Unrestricted normal activity": 0,
        "Limited strenuous activity, can do light activity": 1,
        "Limited activity, can self-care": 2,
        "Limited self-care": 3,
        "Bed/chair bound, no self-care": 4,
    }
    perf_pts = perf_map.get(performance_status, 0)
    breakdown["performance_status"] = {"value": performance_status, "points": perf_pts}
    score += perf_pts

    # Risk category interpretation
    if score <= 4:
        risk_category = "Low risk (adverse outcome ~1-3%)"
    elif score <= 8:
        risk_category = "Moderate risk (adverse outcome ~5-10%)"
    elif score <= 14:
        risk_category = "High risk (adverse outcome ~15-30%)"
    else:
        risk_category = "Very high risk (adverse outcome ~40-60%+)"

    return {
        "priest_score": score,
        "risk_category": risk_category,
        "breakdown": breakdown,
    }


def extract_spo2(text: str) -> int:
    """Extract SpO2 value from clinical text."""
    patterns = [
        r"SpO2\s*(\d+)",
        r"O2 sat\s*(\d+)",
        r"oxygen saturation\s*(\d+)",
        r"SaO2\s*(\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def determine_alertness(physical_exam: str, intact_exam: str, document_content: str) -> str:
    """Determine alertness from clinical notes."""
    combined = f"{physical_exam} {intact_exam} {document_content}".lower()
    if any(kw in combined for kw in ["alert and oriented", "mentation intact", "gcs 15", "awake and alert"]):
        return "Alert"
    if any(kw in combined for kw in ["confused", "not alert", "lethargic", "obtunded", "stupor", "coma"]):
        return "Confused or not alert"
    return "Alert"


def determine_inspired_oxygen(document_content: str, intact_exam: str) -> str:
    """Determine if patient is on supplemental oxygen from clinical notes."""
    combined = f"{document_content} {intact_exam}".lower()
    if any(kw in combined for kw in ["nasal cannula", "supplemental oxygen", "o2 via", "on o2", "on oxygen",
                                       "face mask", "high-flow", "non-rebreather", "venturi", "cpap",
                                       "bipap", "mechanical ventilation", "intubat", "ventilat"]):
        return "Supplemental oxygen"
    return "Air"


def determine_performance_status(personal_history: str, document_content: str) -> str:
    """Determine performance status from clinical notes."""
    combined = f"{personal_history} {document_content}".lower()
    if any(kw in combined for kw in ["bed/chair bound", "bedbound", "no self-care", "fully dependent"]):
        return "Bed/chair bound, no self-care"
    if any(kw in combined for kw in ["limited self-care", "requires assistance with adl", "partially dependent"]):
        return "Limited self-care"
    if any(kw in combined for kw in ["limited activity, can self-care"]):
        return "Limited activity, can self-care"
    if any(kw in combined for kw in ["limited strenuous activity", "can do light activity", "light activity"]):
        return "Limited strenuous activity, can do light activity"
    if any(kw in combined for kw in ["unrestricted", "normal activity", "fully active", "independent at baseline"]):
        if any(kw in combined for kw in ["limited", "restriction"]):
            return "Limited strenuous activity, can do light activity"
        return "Unrestricted normal activity"
    return "Unrestricted normal activity"


async def main():
    parser = argparse.ArgumentParser(description="PRIEST COVID-19 Clinical Severity Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ---- Query patient demographics ----
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    demo_data = parse_mcp_result(demo_result)
    demo_row = demo_data[0] if demo_data else {}
    sex = demo_row.get("gender", "Unknown")
    birth_date = demo_row.get("birth_date")

    # ---- Query vital signs (most recent) ----
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breathe, heart_rate, pulse, systolic_pressure, temperature
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time ASC
            LIMIT 1
            """
        },
    )
    vitals_data = parse_mcp_result(vitals_result)
    vitals_row = vitals_data[0] if vitals_data else {}

    respiratory_rate = int(vitals_row.get("breathe") or 0)
    heart_rate = int(vitals_row.get("heart_rate") or vitals_row.get("pulse") or 0)
    systolic_bp = int(vitals_row.get("systolic_pressure") or 0)
    temperature = float(vitals_row.get("temperature") or 0)

    # ---- Query admission record for SpO2, alertness, oxygen, performance status ----
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, intact_physical_examination, physical_examination, personal_history
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            LIMIT 1
            """
        },
    )
    admit_data = parse_mcp_result(admit_result)
    admit_row = admit_data[0] if admit_data else {}
    document_content = admit_row.get("document_content", "") or ""
    intact_exam = admit_row.get("intact_physical_examination", "") or ""
    physical_exam = admit_row.get("physical_examination", "") or ""
    personal_history = admit_row.get("personal_history", "") or ""

    # ---- Query examination report for age ----
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 1
            """
        },
    )
    exam_data = parse_mcp_result(exam_result)
    exam_row = exam_data[0] if exam_data else {}
    exam_age = exam_row.get("patient_age")

    # Determine age
    age = None
    if exam_age is not None:
        try:
            age = int(exam_age)
        except (ValueError, TypeError):
            age = None
    if age is None and birth_date is not None:
        try:
            if isinstance(birth_date, (datetime, date)):
                today = datetime.now().date()
                bd = birth_date if isinstance(birth_date, date) else birth_date.date()
                age = (today - bd).days // 365
        except Exception:
            age = None

    if age is None:
        # Try to extract age from clinical text as last resort
        age_match = re.search(r'(\d{1,3})[- ]year[- ]old', f"{document_content} {physical_exam}", re.IGNORECASE)
        if age_match:
            age = int(age_match.group(1))

    if age is None:
        print("ERROR: Could not determine patient age.")
        await manager.cleanup()
        sys.exit(1)

    # Extract SpO2 from clinical text
    spo2 = extract_spo2(f"{document_content} {intact_exam}")
    if spo2 is None:
        spo2 = 96  # Default to normal if not found

    # Determine clinical parameters from notes
    alertness = determine_alertness(physical_exam, intact_exam, document_content)
    inspired_oxygen = determine_inspired_oxygen(document_content, intact_exam)
    performance_status = determine_performance_status(personal_history, document_content)

    # Calculate PRIEST score
    result = calculate_priest_score(
        sex=sex,
        age=age,
        respiratory_rate=respiratory_rate,
        oxygen_saturation=spo2,
        heart_rate=heart_rate,
        systolic_bp=systolic_bp,
        temperature=temperature,
        alertness=alertness,
        inspired_oxygen=inspired_oxygen,
        performance_status=performance_status,
    )

    # Output
    print(json.dumps(result, indent=2, ensure_ascii=False))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
