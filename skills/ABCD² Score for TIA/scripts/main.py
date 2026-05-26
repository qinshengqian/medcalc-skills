#!/usr/bin/env python3
"""
ABCD² Score for TIA - Stroke Risk Prediction Calculator

Calculates the ABCD² score to predict short-term stroke risk
following a transient ischemic attack (TIA).

Components:
  A - Age >= 60 years (1 point)
  B - Blood pressure >= 140/90 mmHg (1 point)
  C - Clinical features: unilateral weakness (2 pts), speech disturbance only (1 pt)
  D - Duration: >= 60 min (2 pts), 10-59 min (1 pt), < 10 min (0 pts)
  D - Diabetes (1 point)
"""

import os
import re
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description='ABCD² Score for TIA Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR system')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # =========================================================================
    # Helper function to parse MCP SQL results
    # =========================================================================
    def parse_sql_result(raw_result):
        """Parse the MCP SQL result and return list of row dicts."""
        if raw_result is None:
            return []
        # The result might be a string or already parsed
        if isinstance(raw_result, str):
            try:
                data = json.loads(raw_result)
            except json.JSONDecodeError:
                return []
        else:
            data = raw_result
        # Handle different possible formats
        # Format 1: [{"sql_id": 0, "result": [{...}, ...]}]
        # Format 2: {"result": [{...}, ...]}
        # Format 3: [{...}, ...]
        # Format 4: {"content": [{"text": "..."}]}
        if isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict) and 'result' in data[0]:
                return data[0]['result'] or []
            else:
                return data
        elif isinstance(data, dict):
            if 'result' in data:
                return data['result'] or []
            elif 'content' in data:
                content = data['content']
                if isinstance(content, list) and len(content) > 0:
                    text = content[0].get('text', '')
                    try:
                        inner = json.loads(text)
                        return parse_sql_result_inner(inner)
                    except:
                        return []
            # Could also be the direct result dict
            if 'patient_age' in data or 'systolic_pressure' in data:
                return [data]
        return []

    def parse_sql_result_inner(data):
        if isinstance(data, list) and len(data) > 0:
            if isinstance(data[0], dict) and 'result' in data[0]:
                return data[0]['result'] or []
            else:
                return data
        elif isinstance(data, dict):
            if 'result' in data:
                return data['result'] or []
        return []

    # =========================================================================
    # Step 1: Get patient age from visit_inpatient or patient_information
    # =========================================================================
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT vi.patient_age, vi.patient_age_unit
            FROM visit_inpatient vi
            WHERE vi.patient_id = '{patient_id}'
            LIMIT 1;
            """
        }
    )
    age_rows = parse_sql_result(age_result)
    age = None
    if age_rows and len(age_rows) > 0:
        age = age_rows[0].get('patient_age')
        if age is not None:
            try:
                age = int(age)
            except (ValueError, TypeError):
                age = None

    # =========================================================================
    # Step 2: Get blood pressure from vital_signs
    # =========================================================================
    bp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND systolic_pressure IS NOT NULL
            ORDER BY measure_time DESC
            LIMIT 5;
            """
        }
    )
    bp_rows = parse_sql_result(bp_result)
    systolic = None
    diastolic = None
    if bp_rows:
        # Use the highest BP reading for ABCD²
        max_systolic = 0
        max_diastolic = 0
        for row in bp_rows:
            try:
                s = float(row.get('systolic_pressure', 0))
                d = float(row.get('diastolic_pressure', 0))
                if s > max_systolic:
                    max_systolic = s
                    max_diastolic = d
            except (ValueError, TypeError):
                pass
        systolic = max_systolic if max_systolic > 0 else None
        diastolic = max_diastolic if max_diastolic > 0 else None

    # =========================================================================
    # Step 3: Get clinical features and duration from admission_record
    # =========================================================================
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, past_medical_history
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1;
            """
        }
    )
    adm_rows = parse_sql_result(admission_result)
    chief_complaints = ""
    present_illness = ""
    past_medical_history = ""
    if adm_rows and len(adm_rows) > 0:
        adm = adm_rows[0]
        chief_complaints = adm.get('chief_complaints', '') or ""
        present_illness = adm.get('present_illness', '') or ""
        past_medical_history = adm.get('past_medical_history', '') or ""

    # Also get from diagnostic_record
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC;
            """
        }
    )
    diag_rows = parse_sql_result(diag_result)
    diagnoses = []
    for row in diag_rows:
        dn = row.get('diagnosis_name', '') or ""
        diagnoses.append(dn.lower())

    # =========================================================================
    # Step 4: Get glucose / diabetes from lab results
    # =========================================================================
    glucose_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%glucose%' OR test_item_name ILIKE '%HbA1c%' OR test_item_name ILIKE '%hemoglobin A1c%')
            ORDER BY report_time DESC
            LIMIT 10;
            """
        }
    )
    glucose_rows = parse_sql_result(glucose_result)
    glucose_value = None
    has_diabetes_labs = False
    for row in glucose_rows:
        try:
            val = float(row.get('test_result', 0))
            name = row.get('test_item_name', '').lower()
            if 'hba1c' in name or 'hemoglobin a1c' in name:
                if val >= 6.5:
                    has_diabetes_labs = True
            elif 'glucose' in name:
                glucose_value = val
        except (ValueError, TypeError):
            pass

    # =========================================================================
    # ABCD² Score Calculation
    # =========================================================================

    # A - Age
    age_score = 0
    if age is not None and age >= 60:
        age_score = 1

    # B - Blood Pressure
    bp_score = 0
    if systolic is not None and (systolic >= 140 or (diastolic is not None and diastolic >= 90)):
        bp_score = 1

    # C - Clinical Features
    # Determine from chief complaints, present illness, and physical exam
    clinical_text = (chief_complaints + " " + present_illness).lower()
    clinical_score = 0
    clinical_detail = "Other/None"

    # Check for unilateral weakness (hemiparesis, hemiplegia, unilateral weakness)
    has_unilateral_weakness = False
    weakness_patterns = [
        r'unilateral weakness',
        r'hemiparesis',
        r'hemiplegia',
        r'left.sided weakness',
        r'right.sided weakness',
        r'left arm weakness',
        r'right arm weakness',
        r'left leg weakness',
        r'right leg weakness',
        r'unilateral.+weakness',
        r'weakness.*(left|right|unilateral|one side)',
        r'(left|right).*(arm|leg|face|side).*(weakness|pare)',
    ]
    for pattern in weakness_patterns:
        if re.search(pattern, clinical_text):
            has_unilateral_weakness = True
            break

    # Check for speech disturbance
    has_speech_disturbance = False
    speech_patterns = [
        r'slurred speech',
        r'dysarthria',
        r'speech disturbance',
        r'aphasia',
        r'dysphasia',
        r'speech difficult',
        r'trouble speaking',
        r'cannot speak',
        r'unable to speak',
    ]
    for pattern in speech_patterns:
        if re.search(pattern, clinical_text):
            has_speech_disturbance = True
            break

    if has_unilateral_weakness:
        clinical_score = 2
        clinical_detail = "Unilateral weakness"
    elif has_speech_disturbance:
        clinical_score = 1
        clinical_detail = "Speech disturbance without weakness"
    else:
        clinical_score = 0
        clinical_detail = "Other"

    # D1 - Duration of symptoms
    duration_score = 0
    duration_detail = "Unknown"

    # Try to extract duration from clinical text
    # Look for patterns like "X minutes", "X min", "X-hour"
    duration_minutes = None

    # Pattern: number followed by minute/min (with optional hyphen or space)
    min_match = re.search(r'(\d+)\s*[-]?\s*(?:minute|min)', clinical_text)
    if min_match:
        duration_minutes = int(min_match.group(1))
    else:
        # Pattern: number followed by hour (with optional hyphen or space)
        hour_match = re.search(r'(\d+)\s*[-]?\s*(?:hour|hr)', clinical_text)
        if hour_match:
            duration_minutes = int(hour_match.group(1)) * 60

    if duration_minutes is not None:
        if duration_minutes >= 60:
            duration_score = 2
            duration_detail = f">= 60 minutes ({duration_minutes} min)"
        elif duration_minutes >= 10:
            duration_score = 1
            duration_detail = f"10-59 minutes ({duration_minutes} min)"
        else:
            duration_score = 0
            duration_detail = f"< 10 minutes ({duration_minutes} min)"

    # D2 - Diabetes
    diabetes_score = 0
    diabetes_detail = "No"

    # Check past medical history for diabetes
    pmh_text = past_medical_history.lower()
    no_diabetes_phrases = [
        r'no (known )?diabetes',
        r'no (history of )?diabetes',
        r'denies diabetes',
        r'without diabetes',
    ]
    has_diabetes_phrases = [
        r'diabetes mellitus',
        r'diabetes',
        r'diabetic',
        r'type 1 diabetes',
        r'type 2 diabetes',
        r't2dm',
        r't1dm',
        r'dm2',
        r'dm1',
    ]

    # First check if there's an explicit negation of diabetes
    explicitly_no_diabetes = False
    for pattern in no_diabetes_phrases:
        if re.search(pattern, pmh_text):
            explicitly_no_diabetes = True
            break

    # Check for diabetes in diagnostic records
    diabetes_in_diagnoses = any('diabetes' in d or 'diabetic' in d or 'dm2' in d or 'dm1' in d for d in diagnoses)

    # Check for diabetes in PMH (without negation)
    diabetes_in_pmh = False
    if not explicitly_no_diabetes:
        for pattern in has_diabetes_phrases:
            if re.search(pattern, pmh_text):
                diabetes_in_pmh = True
                break

    if has_diabetes_labs or diabetes_in_diagnoses or diabetes_in_pmh:
        diabetes_score = 1
        diabetes_detail = "Yes"
    elif explicitly_no_diabetes:
        diabetes_score = 0
        diabetes_detail = "No"

    # =========================================================================
    # Calculate Total Score
    # =========================================================================
    total_score = age_score + bp_score + clinical_score + duration_score + diabetes_score

    # Risk Category
    if total_score <= 3:
        risk_category = "Low"
    elif total_score <= 5:
        risk_category = "Moderate"
    else:
        risk_category = "High"

    # =========================================================================
    # Output Results
    # =========================================================================
    print("=" * 60)
    print("ABCD² Score for TIA - Stroke Risk Prediction")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Component Breakdown:")
    print(f"  A - Age: {age} years → Score: {age_score} ({'≥60' if age_score else '<60'})")
    print(f"  B - Blood Pressure: {systolic}/{diastolic} mmHg → Score: {bp_score} ({'≥140/90' if bp_score else '<140/90'})")
    print(f"  C - Clinical Features: {clinical_detail} → Score: {clinical_score}")
    print(f"  D - Duration: {duration_detail} → Score: {duration_score}")
    print(f"  D - Diabetes: {diabetes_detail} → Score: {diabetes_score}")
    print()
    print(f"Total ABCD² Score: {total_score} / 7")
    print(f"Risk Category: {risk_category}")
    print()
    print("Interpretation:")
    if risk_category == "Low":
        print("  Low risk (0-3): 2-day stroke risk ~1.0%, 7-day ~1.2%, 90-day ~3.1%")
        print("  May be considered for urgent outpatient workup with initiation of secondary prevention.")
    elif risk_category == "Moderate":
        print("  Moderate risk (4-5): 2-day stroke risk ~4.1%, 7-day ~5.9%, 90-day ~9.8%")
        print("  Hospital admission recommended for expedited workup (carotid imaging, cardiac monitoring, secondary prevention).")
    else:
        print("  High risk (6-7): 2-day stroke risk ~8.1%, 7-day ~11.7%, 90-day ~17.8%")
        print("  Strong indication for hospital admission and urgent comprehensive evaluation.")
    print("=" * 60)

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())