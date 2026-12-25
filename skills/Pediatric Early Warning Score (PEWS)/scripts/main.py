#!/usr/bin/env python3
"""
Pediatric Early Warning Score (PEWS) Calculator

Calculates PEWS based on patient data from the EHR database.
Score ranges from 0-12, with higher scores indicating greater risk of deterioration.
"""

import os
import sys
import json
import asyncio
import argparse
import re
from datetime import datetime
from mymcp.manager import MCPManager


# Normal vital sign ranges by age group
AGE_RANGES = {
    "0-3 months":  {"hr_min": 100, "hr_max": 150, "rr_min": 30, "rr_max": 60},
    "3-6 months":  {"hr_min": 90,  "hr_max": 140, "rr_min": 30, "rr_max": 45},
    "6-12 months": {"hr_min": 80,  "hr_max": 140, "rr_min": 25, "rr_max": 40},
    "1-3 years":   {"hr_min": 80,  "hr_max": 130, "rr_min": 20, "rr_max": 30},
    "3-5 years":   {"hr_min": 80,  "hr_max": 120, "rr_min": 20, "rr_max": 25},
    "5-8 years":   {"hr_min": 70,  "hr_max": 110, "rr_min": 18, "rr_max": 25},
    "8-12 years":  {"hr_min": 60,  "hr_max": 100, "rr_min": 18, "rr_max": 25},
    "12+ years":   {"hr_min": 55,  "hr_max": 90,  "rr_min": 12, "rr_max": 20},
}


def extract_records(raw_result):
    """Extract records list from MCP SQL query result.
    
    The result can be in various formats:
    - A list like [{"sql_id": 0, "result": [...]}]
    - A dict like {"result": [...]}
    - A string that needs JSON parsing first
    """
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        data = raw_result
    
    # If it's a list with sql_id/result structure
    if isinstance(data, list) and len(data) > 0:
        if isinstance(data[0], dict) and "result" in data[0]:
            return data[0]["result"]
        else:
            return data  # Already a list of records
    
    # If it's a dict with result key
    if isinstance(data, dict) and "result" in data:
        return data["result"]
    
    return []


def get_age_group(age_years):
    """Determine age group for vital sign normal ranges."""
    if age_years is None:
        return "8-12 years"  # default fallback
    age = float(age_years)
    if age < 0.25:
        return "0-3 months"
    elif age < 0.5:
        return "3-6 months"
    elif age < 1:
        return "6-12 months"
    elif age < 3:
        return "1-3 years"
    elif age < 5:
        return "3-5 years"
    elif age < 8:
        return "5-8 years"
    elif age < 12:
        return "8-12 years"
    else:
        return "12+ years"


def calculate_behavior_score(clinical_text):
    """
    Calculate behavior score (0-3) based on clinical documentation.

    0 = Playing/appropriate
    1 = Sleeping
    2 = Irritable
    3 = Lethargic/confused or reduced response to pain
    """
    if not clinical_text:
        return 0

    text = clinical_text.lower()

    # Score 3: Lethargic, confused, reduced response to pain, obtunded
    score3_patterns = [
        r'lethargic', r'obtunded', r'unresponsive', r'reduced response to pain',
        r'does not follow commands', r'abnormal flexion', r'decorticate',
        r'decerebrate', r'abnormal extension', r'incomprehensible',
        r'eye opening to pain', r'gcs.*\b[1-7]\b', r'severely depressed mental',
        r'altered mental status', r'altered responsiveness', r'somnolent'
    ]
    for pattern in score3_patterns:
        if re.search(pattern, text):
            return 3

    # Score 2: Irritable, agitated, restless
    score2_patterns = [
        r'irritable', r'agitated', r'restless', r'fussy'
    ]
    for pattern in score2_patterns:
        if re.search(pattern, text):
            return 2

    # Score 1: Sleeping
    score1_patterns = [
        r'sleeping', r'drowsy', r'sleepy'
    ]
    for pattern in score1_patterns:
        if re.search(pattern, text):
            return 1

    # Score 0: Playing/appropriate (default if no concerning findings)
    return 0


def calculate_cardiovascular_score(hr, age_years, physical_exam_text):
    """
    Calculate cardiovascular score (0-3).

    0 = Pink OR capillary refill 1-2 seconds
    1 = Pale OR capillary refill 3 seconds
    2 = Gray OR capillary refill 4 seconds OR tachycardia 20+ bpm above normal
    3 = Gray and mottled OR capillary refill >=5 seconds OR tachycardia 30+ bpm above normal OR bradycardia
    """
    text = (physical_exam_text or "").lower()

    # Get normal HR for age
    age_group = get_age_group(age_years)
    normal_hr_max = AGE_RANGES[age_group]["hr_max"]
    normal_hr_min = AGE_RANGES[age_group]["hr_min"]

    hr_val = None
    if hr is not None:
        try:
            hr_val = float(hr)
        except (ValueError, TypeError):
            pass

    # Check for Score 3 criteria
    gray_mottled = bool(re.search(r'gray.mottl|mottl|gray and mottl', text))
    cap_refill_5plus = bool(re.search(r'capillary refill.{0,10}(≥|>=|5|greater than 5|over 5|more than 5)', text))
    tachy_30plus = hr_val is not None and hr_val >= normal_hr_max + 30
    bradycardia = hr_val is not None and hr_val < normal_hr_min

    if gray_mottled or cap_refill_5plus or tachy_30plus or bradycardia:
        return 3

    # Check for Score 2 criteria
    gray = bool(re.search(r'\bgray\b', text))
    cap_refill_4 = bool(re.search(r'capillary refill.{0,10}4', text))
    tachy_20plus = hr_val is not None and hr_val >= normal_hr_max + 20

    if gray or cap_refill_4 or tachy_20plus:
        return 2

    # Check for Score 1 criteria
    pale = bool(re.search(r'\bpale\b', text))
    cap_refill_3 = bool(re.search(r'capillary refill.{0,10}3', text))

    if pale or cap_refill_3:
        return 1

    # Score 0: Pink or capillary refill 1-2 seconds
    return 0


def calculate_respiratory_score(rr, age_years, clinical_text):
    """
    Calculate respiratory score (0-3).

    0 = Within normal parameters, no retractions
    1 = >10 above normal OR 30+% FiO2 or 4+ L/min
    2 = >20 above normal and retractions OR 40+% FiO2 or 6+ L/min
    3 = Five below normal with retractions and grunting OR 50% FiO2 or 8+ L/min
    """
    text = (clinical_text or "").lower()

    age_group = get_age_group(age_years)
    normal_rr_max = AGE_RANGES[age_group]["rr_max"]
    normal_rr_min = AGE_RANGES[age_group]["rr_min"]

    rr_val = None
    if rr is not None:
        try:
            rr_val = float(rr)
        except (ValueError, TypeError):
            pass

    # Extract FiO2 from text
    fio2_val = None
    fio2_match = re.search(r'fio2\s*(\d+)%?', text)
    if fio2_match:
        fio2_val = int(fio2_match.group(1))

    # Extract supplemental O2 flow rate
    o2_flow = None
    o2_match = re.search(r'(\d+)\s*l/min', text)
    if o2_match:
        o2_flow = int(o2_match.group(1))

    # Check for intubation/mechanical ventilation
    intubated = bool(re.search(r'intubat|mechanical ventilation|ventilator|endotracheal', text))

    # Score 3: 50% FiO2 or 8+ L/min OR 5 below normal with retractions and grunting
    retractions = bool(re.search(r'retraction', text))
    grunting = bool(re.search(r'grunting', text))
    five_below = rr_val is not None and rr_val <= normal_rr_min - 5

    if (fio2_val is not None and fio2_val >= 50) or (o2_flow is not None and o2_flow >= 8):
        return 3
    if five_below and retractions and grunting:
        return 3
    if intubated:
        # Intubated patients typically score 3 (severe respiratory failure)
        return 3

    # Score 2: >20 above normal and retractions OR 40+% FiO2 or 6+ L/min
    twenty_above = rr_val is not None and rr_val > normal_rr_max + 20
    if (twenty_above and retractions) or (fio2_val is not None and fio2_val >= 40) or (o2_flow is not None and o2_flow >= 6):
        return 2

    # Score 1: >10 above normal using accessory muscles OR 30+% FiO2 or 4+ L/min
    ten_above = rr_val is not None and rr_val > normal_rr_max + 10
    accessory = bool(re.search(r'accessory', text))
    if ten_above or (fio2_val is not None and fio2_val >= 30) or (o2_flow is not None and o2_flow >= 4):
        return 1

    # Score 0: Within normal parameters
    return 0


def calculate_nebulizer_score(orders_text):
    """Calculate nebulizer score (0-1). Score 1 if quarter-hourly nebulizers."""
    if not orders_text:
        return 0
    text = orders_text.lower()
    if re.search(r'quarter.hourly|qh.*nebul|nebul.*qh|continuous.*nebul', text):
        return 1
    return 0


def calculate_vomiting_score(clinical_text, is_post_surgical):
    """Calculate vomiting score (0-1). Score 1 if persistent vomiting post-surgery."""
    if not is_post_surgical:
        return 0
    text = (clinical_text or "").lower()
    if re.search(r'persistent.*vomit|vomit.*persistent|intractable.*vomit', text):
        return 1
    return 0


def determine_risk_category(total_pews):
    """Determine risk category based on total PEWS score."""
    if total_pews >= 6:
        return "Critical"
    elif total_pews >= 4:
        return "High"
    elif total_pews >= 2:
        return "Medium"
    else:
        return "Low"


def get_risk_action(risk_category):
    """Get recommended action based on risk category."""
    actions = {
        "Low": "Routine monitoring",
        "Medium": "Increase monitoring frequency, inform senior staff",
        "High": "Urgent review by senior clinician, consider ICU consultation",
        "Critical": "Immediate escalation, activate resuscitation team, ICU admission"
    }
    return actions.get(risk_category, "Unknown")


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get patient information (age)
        pi_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT pi.patient_id, pi.gender, pi.birth_date,
                           vi.patient_age, vi.patient_age_unit
                           FROM patient_information pi
                           JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
                           WHERE pi.patient_id = '{patient_id}'
                           LIMIT 1"""
            }
        )

        pi_records = extract_records(pi_result)
        if not pi_records:
            print(f"Error: No patient information found for {patient_id}")
            return

        patient_info = pi_records[0]
        age_years = patient_info.get("patient_age")
        age_unit = patient_info.get("patient_age_unit", "")

        if age_years is not None:
            try:
                if age_unit and "month" in age_unit.lower():
                    age_years = float(age_years) / 12
                else:
                    age_years = float(age_years)
            except (ValueError, TypeError):
                age_years = None

        # Step 2: Get vital signs
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, measure_time, breathe,
                           pulse, heart_rate, systolic_pressure, diastolic_pressure,
                           temperature, height, weight
                           FROM vital_signs
                           WHERE patient_id = '{patient_id}'
                           ORDER BY measure_time DESC NULLS LAST LIMIT 5"""
            }
        )

        vs_records = extract_records(vs_result)
        if not vs_records:
            print(f"Error: No vital signs found for {patient_id}")
            return

        latest_vs = vs_records[0]
        heart_rate = latest_vs.get("heart_rate") or latest_vs.get("pulse")
        respiratory_rate = latest_vs.get("breathe")
        systolic_bp = latest_vs.get("systolic_pressure")
        diastolic_bp = latest_vs.get("diastolic_pressure")

        # Step 3: Get admission record (clinical notes)
        ar_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, chief_complaints,
                           present_illness, physical_examination, admission_diagnosis
                           FROM admission_record
                           WHERE patient_id = '{patient_id}'
                           ORDER BY create_time DESC LIMIT 5"""
            }
        )

        ar_records = extract_records(ar_result)
        admission_record = ar_records[0] if ar_records else {}

        present_illness = admission_record.get("present_illness", "")
        physical_exam = admission_record.get("physical_examination", "")
        chief_complaints = admission_record.get("chief_complaints", "")
        clinical_text = f"{chief_complaints} {present_illness} {physical_exam}"

        # Step 4: Get examination reports for additional FiO2 and respiratory details
        er_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT patient_id, exam_type, exam_item_name,
                           exam_findings, exam_conclusion
                           FROM examination_report
                           WHERE patient_id = '{patient_id}'
                           ORDER BY report_time DESC LIMIT 5"""
            }
        )

        er_records = extract_records(er_result)
        exam_text = ""
        for record in er_records:
            if isinstance(record, dict):
                exam_text += f" {record.get('exam_findings', '')} {record.get('exam_conclusion', '')}"

        combined_clinical_text = f"{clinical_text} {exam_text}"

        # Step 5: Check for nebulizer orders
        nb_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT order_name FROM order_inpatient
                           WHERE patient_id = '{patient_id}'
                           AND order_name ILIKE '%nebul%'
                           ORDER BY create_time DESC LIMIT 5"""
            }
        )

        nb_records = extract_records(nb_result)
        orders_text = " ".join([
            r.get("order_name", "") if isinstance(r, dict) else str(r)
            for r in nb_records
        ])

        # Step 6: Check for surgical status
        surg_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""SELECT order_name FROM order_inpatient
                           WHERE patient_id = '{patient_id}'
                           AND order_name ILIKE '%surg%'
                           ORDER BY create_time DESC LIMIT 5"""
            }
        )

        surg_records = extract_records(surg_result)
        is_post_surgical = len(surg_records) > 0

        # Step 7: Calculate PEWS component scores
        behavior_score = calculate_behavior_score(combined_clinical_text)
        cardiovascular_score = calculate_cardiovascular_score(heart_rate, age_years, physical_exam)
        respiratory_score = calculate_respiratory_score(respiratory_rate, age_years, combined_clinical_text)
        nebulizer_score = calculate_nebulizer_score(orders_text)
        vomiting_score = calculate_vomiting_score(combined_clinical_text, is_post_surgical)

        total_pews = behavior_score + cardiovascular_score + respiratory_score + nebulizer_score + vomiting_score
        risk_category = determine_risk_category(total_pews)
        risk_action = get_risk_action(risk_category)

        age_group = get_age_group(age_years)

        # Step 8: Output results
        result = {
            "patient_id": patient_id,
            "age_years": age_years,
            "age_group": age_group,
            "heart_rate": heart_rate,
            "respiratory_rate": respiratory_rate,
            "systolic_bp": systolic_bp,
            "diastolic_bp": diastolic_bp,
            "component_scores": {
                "behavior_score": behavior_score,
                "cardiovascular_score": cardiovascular_score,
                "respiratory_score": respiratory_score,
                "nebulizer_score": nebulizer_score,
                "vomiting_score": vomiting_score
            },
            "total_pews": total_pews,
            "risk_category": risk_category,
            "recommended_action": risk_action
        }

        print(json.dumps(result, indent=2, ensure_ascii=False))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PEWS Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
