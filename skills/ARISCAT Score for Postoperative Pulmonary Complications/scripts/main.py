#!/usr/bin/env python3
"""
ARISCAT Score for Postoperative Pulmonary Complications Calculator

Assesses risk of postoperative pulmonary complications based on:
- Age
- Preoperative SpO2
- Respiratory infection in last month
- Preoperative hemoglobin (anemia)
- Surgical site
- Duration of surgery
- Emergency surgery
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_result(result):
    """Parse MCP execute result which may be a string or dict."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            # If parsed is a dict with 'result' key, extract inner result
            if isinstance(parsed, dict) and 'result' in parsed:
                inner = parsed['result']
                if isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        return inner
                return inner
            return parsed
        except (json.JSONDecodeError, TypeError):
            return result
    elif isinstance(result, dict):
        if 'result' in result:
            inner = result['result']
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return inner
            return inner
        return result
    return result


def get_first_row(rows):
    """Get the first row from query results."""
    if isinstance(rows, list) and len(rows) > 0:
        row = rows[0]
        # Handle case where rows contain dicts with sql_id and result
        if isinstance(row, dict) and 'result' in row:
            inner = row['result']
            if isinstance(inner, list) and len(inner) > 0:
                return inner[0]
            elif isinstance(inner, dict):
                return inner
        return row
    return {}


async def get_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # 1. Get patient age and admission info
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT vi.patient_age, vi.gender, vi.major_diagnosis
            FROM visit_inpatient vi
            WHERE vi.patient_id = '{patient_id}' AND vi.is_valid = true;
            """
        }
    )
    rows = parse_result(result)
    if rows:
        row = get_first_row(rows)
        data["age"] = row.get("patient_age")
        data["gender"] = row.get("gender")
        data["major_diagnosis"] = row.get("major_diagnosis", "")

    # 2. Get anesthesia/surgery details
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT ar.propose_surgery_name, ar.intraoperative_surgical_name,
                   ar.anesthesia_type, ar.anesthesia_real_duration,
                   ar.asa_class_code, ar.height, ar.weight
            FROM anethesia_record ar
            WHERE ar.patient_id = '{patient_id}' AND ar.is_valid = true;
            """
        }
    )
    rows = parse_result(result)
    if rows:
        row = get_first_row(rows)
        data["surgery_name"] = row.get("intraoperative_surgical_name", row.get("propose_surgery_name", ""))
        data["anesthesia_type"] = row.get("anesthesia_type", "")
        data["surgery_duration"] = row.get("anesthesia_real_duration")
        data["asa_class"] = row.get("asa_class_code", "")
        data["height"] = row.get("height")
        data["weight"] = row.get("weight")

    # 3. Get preoperative hemoglobin
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT lr.test_item_name, lr.test_result, lr.unit, lr.report_time
            FROM laboratory_result lr
            WHERE lr.patient_id = '{patient_id}' AND lr.is_valid = true
              AND (lr.test_item_name ILIKE '%hemoglobin%' OR lr.test_item_name ILIKE '%Hb%' OR lr.test_item_name ILIKE '%HGB%')
            ORDER BY lr.report_time DESC LIMIT 3;
            """
        }
    )
    rows = parse_result(result)
    if rows:
        row = get_first_row(rows)
        try:
            data["hemoglobin"] = float(str(row.get("test_result", "0")).replace(">", "").replace("<", ""))
        except (ValueError, TypeError):
            data["hemoglobin"] = None
        data["hemoglobin_unit"] = row.get("unit", "")

    # 4. Get admission record for SpO2, respiratory infection history
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT ar.past_medical_history, ar.physical_examination, ar.accessory_examination
            FROM admission_record ar
            WHERE ar.patient_id = '{patient_id}' AND ar.is_valid = true;
            """
        }
    )
    rows = parse_result(result)
    if rows:
        row = get_first_row(rows)
        data["past_medical_history"] = row.get("past_medical_history", "")
        data["physical_examination"] = row.get("physical_examination", "")
        data["accessory_examination"] = row.get("accessory_examination", "")

    # 5. Get vital signs
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT vs.measure_time, vs.breathe, vs.pulse, vs.systolic_pressure
            FROM vital_signs vs
            WHERE vs.patient_id = '{patient_id}' AND vs.is_valid = true
            ORDER BY vs.measure_time DESC LIMIT 5;
            """
        }
    )
    rows = parse_result(result)
    if rows:
        row = get_first_row(rows)
        data["respiratory_rate"] = row.get("breathe")
        data["pulse"] = row.get("pulse")

    await manager.cleanup()
    return data


def extract_spo2(data: dict) -> int:
    """Extract preoperative SpO2 from clinical text."""
    for field in ["physical_examination", "accessory_examination"]:
        text = data.get(field, "")
        match = re.search(r'(?:SpO2|O2 sat|oxygen saturation|saturation)\s*(?:of|is|=|:)?\s*(\d{2,3})%?', text, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def determine_surgical_site(surgery_name: str) -> str:
    """Determine surgical site category from surgery name."""
    surgery_lower = surgery_name.lower()
    if any(term in surgery_lower for term in ["thorac", "lung", "esophagectomy", "cardiac", "lobectomy", "pneumonectomy"]):
        return "intrathoracic"
    if any(term in surgery_lower for term in ["gastrectomy", "hepatectomy", "pancreat", "cholecystect", "splen", "biliary", "liver resection", "upper abdominal"]):
        return "upper_abdominal"
    return "peripheral"


def is_emergency_surgery(data: dict) -> bool:
    """Determine if surgery is emergency/urgent based on context."""
    diagnosis = data.get("major_diagnosis", "").lower()
    surgery = data.get("surgery_name", "").lower()
    if "fracture" in diagnosis or "fracture" in surgery:
        if any(term in surgery for term in ["open reduction", "orif", "fixation"]):
            return True
    return False


def has_respiratory_infection(data: dict) -> bool:
    """Check for respiratory infection in last month from clinical text."""
    for field in ["past_medical_history", "physical_examination", "accessory_examination"]:
        text = data.get(field, "").lower()
        if any(term in text for term in ["pneumonia", "bronchitis", "respiratory infection", "uri", "upper respiratory", "chest infection", "lrti", "lower respiratory"]):
            if any(term in text for term in ["recent", "last month", "current", "acute", "active"]):
                return True
    return False


def calculate_ariscat(data: dict) -> dict:
    """Calculate ARISCAT score from patient data."""
    scores = {}
    details = {}

    # 1. Age score
    age = data.get("age")
    if age is not None:
        age = int(age)
        if age >= 80:
            scores["age"] = 16
        elif age >= 70:
            scores["age"] = 8
        elif age >= 60:
            scores["age"] = 4
        else:
            scores["age"] = 0
        details["age"] = age
    else:
        scores["age"] = 0
        details["age"] = "Unknown"

    # 2. Preoperative SpO2 score
    spo2 = extract_spo2(data)
    if spo2 is not None:
        if spo2 <= 90:
            scores["spo2"] = 24
        elif spo2 <= 95:
            scores["spo2"] = 8
        else:
            scores["spo2"] = 0
        details["preoperative_spo2"] = spo2
    else:
        scores["spo2"] = 0
        details["preoperative_spo2"] = "Unknown"

    # 3. Respiratory infection in last month
    resp_infection = has_respiratory_infection(data)
    scores["respiratory_infection"] = 17 if resp_infection else 0
    details["respiratory_infection_last_month"] = resp_infection

    # 4. Preoperative anemia (Hb ≤ 10 g/dL)
    hemoglobin = data.get("hemoglobin")
    if hemoglobin is not None:
        anemia = hemoglobin <= 10.0
        scores["anemia"] = 11 if anemia else 0
        details["hemoglobin_g_dL"] = hemoglobin
        details["anemia"] = anemia
    else:
        scores["anemia"] = 0
        details["hemoglobin_g_dL"] = "Unknown"
        details["anemia"] = "Unknown"

    # 5. Surgical site
    surgery_name = data.get("surgery_name", "")
    surgical_site = determine_surgical_site(surgery_name)
    if surgical_site == "intrathoracic":
        scores["surgical_site"] = 24
    elif surgical_site == "upper_abdominal":
        scores["surgical_site"] = 15
    else:
        scores["surgical_site"] = 0
    details["surgical_site"] = surgical_site
    details["surgery_name"] = surgery_name

    # 6. Duration of surgery
    duration = data.get("surgery_duration")
    if duration is not None:
        duration = float(duration)
        if duration > 3:
            scores["duration"] = 23
        elif duration >= 2:
            scores["duration"] = 16
        else:
            scores["duration"] = 0
        details["surgery_duration_hours"] = duration
    else:
        scores["duration"] = 0
        details["surgery_duration_hours"] = "Unknown"

    # 7. Emergency surgery
    emergency = is_emergency_surgery(data)
    scores["emergency"] = 8 if emergency else 0
    details["emergency_surgery"] = emergency

    # Calculate total
    total_score = sum(scores.values())

    # Risk category
    if total_score >= 45:
        risk_category = "High"
    elif total_score >= 26:
        risk_category = "Intermediate"
    else:
        risk_category = "Low"

    return {
        "component_scores": scores,
        "details": details,
        "total_score": total_score,
        "risk_category": risk_category
    }


async def main_async(patient_id: str):
    """Main async function."""
    print("=" * 60)
    print("ARISCAT Score Calculator")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Fetch patient data
    data = await get_patient_data(patient_id)

    # Calculate ARISCAT score
    result = calculate_ariscat(data)

    # Display results
    print("\n--- Component Scores ---")
    component_labels = {
        "age": "Age (years)",
        "spo2": "Preoperative SpO2 (%)",
        "respiratory_infection": "Respiratory infection (last month)",
        "anemia": "Preoperative anemia (Hb ≤10 g/dL)",
        "surgical_site": "Surgical site",
        "duration": "Duration of surgery (hours)",
        "emergency": "Emergency surgery"
    }

    detail_key_map = {
        "age": "age",
        "spo2": "preoperative_spo2",
        "respiratory_infection": "respiratory_infection_last_month",
        "anemia": "hemoglobin_g_dL",
        "surgical_site": "surgical_site",
        "duration": "surgery_duration_hours",
        "emergency": "emergency_surgery"
    }

    for key, label in component_labels.items():
        score = result["component_scores"].get(key, 0)
        detail_key = detail_key_map.get(key, key)
        detail_val = result["details"].get(detail_key, "N/A")
        print(f"  {label}: {detail_val} → {score} points")

    print("\n--- Total Score ---")
    print(f"  ARISCAT Score: {result['total_score']} points")

    print("\n--- Risk Category ---")
    if result["risk_category"] == "High":
        print(f"  HIGH RISK (≥45 points)")
        print(f"  → Implement aggressive pulmonary prevention:")
        print(f"     - Incentive spirometry q1h while awake")
        print(f"     - Deep breathing exercises")
        print(f"     - Early mobilization")
        print(f"     - Selective CPAP/BiPAP consideration")
        print(f"     - Enhanced postoperative respiratory monitoring")
        print(f"     - Minimize opioid use; consider multimodal analgesia")
    elif result["risk_category"] == "Intermediate":
        print(f"  INTERMEDIATE RISK (26-44 points)")
        print(f"  → Consider enhanced monitoring and lung expansion strategies")
    else:
        print(f"  LOW RISK (≤25 points)")
        print(f"  → Standard perioperative care sufficient")

    print("\n" + "=" * 60)
    return result


def main():
    parser = argparse.ArgumentParser(description="Calculate ARISCAT Score for Postoperative Pulmonary Complications")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
    return result


if __name__ == "__main__":
    main()
