#!/usr/bin/env python3
"""
TASH Score (Trauma Associated Severe Hemorrhage) Calculator

Predicts the need for massive transfusion based on clinical and laboratory data.
"""

import os
import sys
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


def extract_numeric(value):
    """Extract numeric value from a string that may contain units (e.g., '82 mmHg', '132 /min')."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        import re
        match = re.search(r'-?\d+\.?\d*', value)
        if match:
            return float(match.group())
    return None


def parse_sql_result(result):
    """Parse SQL result from MCP manager, handling various formats."""
    def unwrap(data):
        """Unwrap nested result format like [{"sql_id": 0, "result": [...]}]."""
        if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict) and 'result' in data[0]:
            return data[0]['result']
        return data

    if isinstance(result, list):
        return unwrap(result)
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list):
                return unwrap(parsed)
            return parsed if isinstance(parsed, list) else [parsed]
        except json.JSONDecodeError:
            return []
    return []


def calculate_tash_score(sex, hemoglobin, base_excess, sbp, heart_rate,
                         fast_positive, unstable_pelvic_fracture,
                         open_or_dislocated_femur_fracture):
    """
    Calculate the TASH Score based on clinical and laboratory parameters.

    Returns:
        tuple: (total_score, component_scores dict)
    """
    components = {}

    # 1. Sex (Male = +1, Female = 0)
    components['sex'] = 1 if sex and sex.lower() == 'male' else 0

    # 2. Hemoglobin (g/dL)
    try:
        hgb = float(hemoglobin)
        if hgb < 7:
            components['hemoglobin'] = 8
        elif hgb < 9:
            components['hemoglobin'] = 6
        elif hgb < 10:
            components['hemoglobin'] = 4
        elif hgb < 11:
            components['hemoglobin'] = 3
        elif hgb < 12:
            components['hemoglobin'] = 2
        else:
            components['hemoglobin'] = 0
    except (ValueError, TypeError):
        components['hemoglobin'] = 0

    # 3. Base Excess (mmol/L)
    try:
        be = float(base_excess)
        if be < -10:
            components['base_excess'] = 4
        elif be < -6:
            components['base_excess'] = 3
        elif be < -2:
            components['base_excess'] = 1
        else:
            components['base_excess'] = 0
    except (ValueError, TypeError):
        components['base_excess'] = 0

    # 4. Systolic Blood Pressure (mm Hg)
    try:
        systolic = float(sbp)
        if systolic < 100:
            components['sbp'] = 4
        elif systolic < 120:
            components['sbp'] = 1
        else:
            components['sbp'] = 0
    except (ValueError, TypeError):
        components['sbp'] = 0

    # 5. Heart Rate (bpm)
    try:
        hr = float(heart_rate)
        components['heart_rate'] = 2 if hr > 120 else 0
    except (ValueError, TypeError):
        components['heart_rate'] = 0

    # 6. Positive FAST for Intra-Abdominal Fluid (Yes = +3, No = 0)
    components['fast_positive'] = 3 if fast_positive else 0

    # 7. Clinically Unstable Pelvic Fracture (Yes = +6, No = 0)
    components['unstable_pelvic_fracture'] = 6 if unstable_pelvic_fracture else 0

    # 8. Open or Dislocated Femur Fracture (Yes = +3, No = 0)
    components['open_or_dislocated_femur_fracture'] = 3 if open_or_dislocated_femur_fracture else 0

    total = sum(components.values())
    return total, components


def get_risk_level(score):
    """Determine risk level based on TASH Score."""
    if score >= 16:
        return "Very High"
    elif score >= 12:
        return "High"
    elif score >= 8:
        return "Moderate"
    else:
        return "Low"


def get_mt_probability(score):
    """Estimate probability of massive transfusion based on TASH Score."""
    if score >= 26:
        return "~90%+"
    elif score >= 22:
        return "~70-90%"
    elif score >= 18:
        return "~50-70%"
    elif score >= 16:
        return "~40-50%"
    elif score >= 14:
        return "~30-40%"
    elif score >= 12:
        return "~20-30%"
    elif score >= 10:
        return "~15-20%"
    elif score >= 8:
        return "~10-15%"
    else:
        return "~5%"


async def main(patient_id):
    """Main function to calculate TASH Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Get patient sex from patient_information
        result_sex = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}'"}
        )
        sex_data = parse_sql_result(result_sex)
        sex = None
        if sex_data and len(sex_data) > 0:
            sex = sex_data[0].get('gender', None)

        # 2. Get initial hemoglobin and base excess from laboratory_result
        result_labs = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT test_item_name, test_result, report_time
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                  AND (test_item_name = 'Hemoglobin' OR test_item_name ILIKE '%Base Excess%')
                  AND is_valid IS NOT FALSE
                ORDER BY report_time ASC
            """}
        )
        labs_data = parse_sql_result(result_labs)

        hemoglobin = None
        base_excess = None
        hemoglobin_values = []
        base_excess_values = []
        for lab in labs_data:
            lab_name = lab.get('test_item_name') if isinstance(lab, dict) else None
            lab_val = lab.get('test_result') if isinstance(lab, dict) else None
            if lab_name == 'Hemoglobin' and lab_val is not None:
                try:
                    hemoglobin_values.append(float(lab_val))
                except (ValueError, TypeError):
                    pass
            elif lab_name and 'base excess' in lab_name.lower() and lab_val is not None:
                base_excess_values.append(lab_val)
        # Use the lowest hemoglobin value - this best reflects hemorrhage severity and
        # is the most clinically relevant value for predicting massive transfusion need
        if hemoglobin_values:
            hemoglobin = min(hemoglobin_values)
        if base_excess_values:
            base_excess = base_excess_values[-1]  # Use most recent base excess

        # 3. Get initial vital signs (SBP and HR) from vital_signs
        result_vitals = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT systolic_pressure, heart_rate, pulse, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                  AND is_valid IS NOT FALSE
                ORDER BY measure_time ASC
                LIMIT 1
            """}
        )
        vitals_data = parse_sql_result(result_vitals)
        sbp = None
        heart_rate = None
        if vitals_data and len(vitals_data) > 0:
            sbp_raw = vitals_data[0].get('systolic_pressure')
            hr_raw = vitals_data[0].get('heart_rate') or vitals_data[0].get('pulse')
            sbp = extract_numeric(sbp_raw)
            heart_rate = extract_numeric(hr_raw)

        # 4. Check FAST result from examination_report
        result_fast = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT exam_conclusion, exam_findings, intact_exam_report
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                  AND (exam_item_name ILIKE '%FAST%' OR exam_item_name ILIKE '%focused assessment%')
                  AND is_valid IS NOT FALSE
                LIMIT 1
            """}
        )
        fast_data = parse_sql_result(result_fast)
        fast_positive = False
        if fast_data and len(fast_data) > 0:
            fast_text = ((fast_data[0].get('exam_conclusion') or '') + ' ' +
                        (fast_data[0].get('exam_findings') or '') + ' ' +
                        (fast_data[0].get('intact_exam_report') or '')).lower()
            fast_positive = 'positive' in fast_text and 'fluid' in fast_text

        # 5. Check for unstable pelvic fracture from diagnostic_record
        result_pelvis = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT diagnosis_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                  AND (diagnosis_name ILIKE '%pelvic%' OR diagnosis_name ILIKE '%pelvis%')
                  AND (diagnosis_name ILIKE '%unstable%' OR diagnosis_name ILIKE '%fracture%')
                  AND is_valid IS NOT FALSE
            """}
        )
        pelvis_data = parse_sql_result(result_pelvis)
        unstable_pelvic_fracture = False
        for dx in pelvis_data:
            dx_name = ((dx.get('diagnosis_name') if isinstance(dx, dict) else str(dx)) or '').lower()
            if 'unstable' in dx_name and ('pelvic' in dx_name or 'pelvis' in dx_name):
                unstable_pelvic_fracture = True
                break

        # 6. Check for open/dislocated femur fracture from diagnostic_record
        result_femur = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT diagnosis_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                  AND (diagnosis_name ILIKE '%femur%')
                  AND (diagnosis_name ILIKE '%open%' OR diagnosis_name ILIKE '%dislocated%' OR diagnosis_name ILIKE '%fracture%')
                  AND is_valid IS NOT FALSE
            """}
        )
        femur_data = parse_sql_result(result_femur)
        open_or_dislocated_femur_fracture = False
        for dx in femur_data:
            dx_name = ((dx.get('diagnosis_name') if isinstance(dx, dict) else str(dx)) or '').lower()
            if 'femur' in dx_name and ('open' in dx_name or 'dislocated' in dx_name):
                open_or_dislocated_femur_fracture = True
                break

        # Calculate TASH Score
        total_score, components = calculate_tash_score(
            sex=sex,
            hemoglobin=hemoglobin,
            base_excess=base_excess,
            sbp=sbp,
            heart_rate=heart_rate,
            fast_positive=fast_positive,
            unstable_pelvic_fracture=unstable_pelvic_fracture,
            open_or_dislocated_femur_fracture=open_or_dislocated_femur_fracture
        )

        risk_level = get_risk_level(total_score)
        mt_probability = get_mt_probability(total_score)

        # Output results
        print("=" * 60)
        print("TASH Score (Trauma Associated Severe Hemorrhage)")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")
        print(f"\nComponent Scores:")
        print(f"  Sex (Male=+1, Female=0):           {components['sex']}")
        print(f"  Hemoglobin ({hemoglobin} g/dL):        {components['hemoglobin']}")
        print(f"  Base Excess ({base_excess} mmol/L):       {components['base_excess']}")
        print(f"  Systolic BP ({sbp} mm Hg):           {components['sbp']}")
        print(f"  Heart Rate ({heart_rate} bpm):           {components['heart_rate']}")
        print(f"  Positive FAST:                     {components['fast_positive']}")
        print(f"  Unstable Pelvic Fracture:          {components['unstable_pelvic_fracture']}")
        print(f"  Open/Dislocated Femur Fracture:    {components['open_or_dislocated_femur_fracture']}")
        print(f"\n{'-' * 40}")
        print(f"Total TASH Score: {total_score}")
        print(f"Risk Level: {risk_level}")
        print(f"Estimated MT Probability: {mt_probability}")
        rec = 'ACTIVATE Massive Transfusion Protocol' if total_score >= 16 else 'Consider MTP activation; monitor closely'
        print(f"\nRecommendation: {rec}")
        print("=" * 60)

        return {
            "tash_score": total_score,
            "components": components,
            "risk_level": risk_level,
            "mt_probability": mt_probability
        }
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TASH Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))