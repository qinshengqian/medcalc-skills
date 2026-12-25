#!/usr/bin/env python3
"""
TIMI Risk Score for STEMI Calculator

Calculates the TIMI Risk Score for patients presenting with ST-elevation
myocardial infarction (STEMI) to estimate 30-day all-cause mortality.

Score components (total 0-14):
1. Age: <65=0, 65-74=2, >=75=3
2. Diabetes, Hypertension, or Angina: +1
3. Systolic BP <100 mmHg: +3
4. Heart rate >100 bpm: +2
5. Killip Class II-IV: +2
6. Weight <67 kg: +1
7. Anterior ST elevation or LBBB: +1
8. Time to treatment >4 hours: +1
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


def extract_number(val):
    """Extract numeric value from a string that may contain units (e.g., '132 mmHg', '104 bpm')."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    val_str = str(val).strip()
    match = re.search(r'[-+]?(?:\d+\.?\d*|\.\d+)', val_str)
    if match:
        return float(match.group(0))
    return None


def parse_sql_result(result):
    """Parse SQL result from MCP execution.

    The MCP manager returns results in a nested format like:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    """
    def try_parse(val):
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except json.JSONDecodeError:
                return []
        if isinstance(val, list):
            if val and isinstance(val[0], dict):
                if 'sql_id' in val[0] and 'result' in val[0]:
                    all_rows = []
                    for item in val:
                        if isinstance(item, dict) and 'result' in item:
                            inner = item['result']
                            if isinstance(inner, list):
                                all_rows.extend(inner)
                            elif isinstance(inner, str):
                                try:
                                    parsed = json.loads(inner)
                                    if isinstance(parsed, list):
                                        all_rows.extend(parsed)
                                except json.JSONDecodeError:
                                    pass
                    return all_rows
                return val
            return val
        if isinstance(val, dict):
            for key in ['result', 'rows', 'data', 'output']:
                if key in val:
                    inner = val[key]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except json.JSONDecodeError:
                            continue
                    parsed = try_parse(inner)
                    if parsed:
                        return parsed
            if any(k in val for k in ['patient_id', 'birth_date', 'diagnosis_name', 'systolic_pressure']):
                return [val]
        return []

    return try_parse(result)


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP and return parsed rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    return parse_sql_result(result)


async def main_async(patient_id):
    """Main async function to calculate TIMI Risk Score for STEMI."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # --- Step 1: Get patient demographics (age) ---
        demographics = await execute_sql(manager,
            f"SELECT patient_id, birth_date, gender FROM patient_information WHERE patient_id = '{patient_id}'"
        )
        if not demographics:
            print(f"ERROR: Patient {patient_id} not found")
            return
        demo = demographics[0]
        birth_date = demo.get('birth_date')
        age = None
        if birth_date:
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
            age = (datetime.now().date() - birth_date).days // 365

        # Fallback: try to get age from exam reports
        if age is None:
            exams_age = await execute_sql(manager,
                f"SELECT patient_age, patient_age_unit FROM examination_report WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL LIMIT 1"
            )
            if exams_age:
                age_val = exams_age[0].get('patient_age')
                if age_val:
                    age = int(float(age_val))

        # Fallback: try to extract from admission notes
        if age is None:
            adm_notes = await execute_sql(manager,
                f"SELECT present_illness, physical_examination FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1"
            )
            if adm_notes:
                notes = (adm_notes[0].get('present_illness', '') or '') + ' ' + (adm_notes[0].get('physical_examination', '') or '')
                age_match = re.search(r'(\d{1,3})[- ]year[- ]old', notes, re.IGNORECASE)
                if age_match:
                    age = int(age_match.group(1))

        if age is None:
            print(f"ERROR: Could not determine patient age for {patient_id}")
            return

        # --- Step 2: Get vital signs (SBP, HR, weight) ---
        vitals = await execute_sql(manager,
            f"SELECT systolic_pressure, diastolic_pressure, heart_rate, weight FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 1"
        )
        if not vitals:
            print(f"ERROR: No vital signs found for {patient_id}")
            return
        vs = vitals[0]
        sbp = int(extract_number(vs['systolic_pressure']))
        heart_rate = int(extract_number(vs['heart_rate']))
        weight = extract_number(vs['weight']) if vs.get('weight') else None

        # --- Step 3: Get diagnostic records ---
        diagnoses = await execute_sql(manager,
            f"SELECT diagnosis_name, diagnosis_class_name FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true"
        )
        diagnosis_names = [d['diagnosis_name'].lower() for d in diagnoses if isinstance(d, dict)]

        # --- Step 4: Get admission record ---
        admission = await execute_sql(manager,
            f"SELECT admission_time, present_illness, physical_examination, admission_diagnosis FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 1"
        )
        if not admission:
            print(f"ERROR: No admission record found for {patient_id}")
            return
        adm = admission[0]

        # --- Step 5: Calculate TIMI STEMI Score ---
        score = 0
        details = []

        # 1. Age
        if age >= 75:
            age_points = 3
            age_label = '>=75'
        elif age >= 65:
            age_points = 2
            age_label = '65-74'
        else:
            age_points = 0
            age_label = '<65'
        score += age_points
        details.append(f"Age: {age} years ({age_label}) -> {age_points} points")

        # 2. Diabetes, Hypertension, or Angina
        has_dm = any('diabetes' in d for d in diagnosis_names)
        has_htn = any('hypertension' in d for d in diagnosis_names)
        has_angina = any('angina' in d for d in diagnosis_names)
        dha_present = has_dm or has_htn or has_angina
        dha_points = 1 if dha_present else 0
        score += dha_points
        details.append(f"Diabetes/Hypertension/Angina: {'Yes' if dha_present else 'No'} (DM={has_dm}, HTN={has_htn}, Angina={has_angina}) -> {dha_points} points")

        # 3. Systolic BP < 100 mmHg
        sbp_points = 3 if sbp < 100 else 0
        score += sbp_points
        details.append(f"Systolic BP: {sbp} mmHg ({'<100' if sbp < 100 else '>=100'}) -> {sbp_points} points")

        # 4. Heart rate > 100 bpm
        hr_points = 2 if heart_rate > 100 else 0
        score += hr_points
        details.append(f"Heart Rate: {heart_rate} bpm ({'>100' if heart_rate > 100 else '<=100'}) -> {hr_points} points")

        # 5. Killip Class II-IV (JVD or any pulmonary exam findings of CHF)
        physical_exam = (adm.get('physical_examination') or '').lower()
        admission_dx = (adm.get('admission_diagnosis') or '').lower()
        present_illness = (adm.get('present_illness') or '').lower()

        killip_ii_or_higher = False
        killip_indicators = []
        for indicator in ['rales', 'crackles', 'jvd', 'jugular venous distention',
                          'pulmonary congestion', 'killip ii', 'killip iii', 'killip iv',
                          's3', 'chf', 'congestive heart failure', 'pulmonary edema']:
            for source_text in [physical_exam, admission_dx]:
                if indicator in source_text:
                    # Check for negation patterns before the indicator
                    negation_patterns = [
                        r'no\s+' + re.escape(indicator),
                        r'without\s+' + re.escape(indicator),
                        r'absent\s+' + re.escape(indicator),
                        r'negative\s+(?:for\s+)?' + re.escape(indicator),
                        r'denies\s+' + re.escape(indicator),
                    ]
                    negated = any(re.search(pat, source_text) for pat in negation_patterns)
                    if not negated:
                        killip_ii_or_higher = True
                        killip_indicators.append(indicator)
                    break
        killip_points = 2 if killip_ii_or_higher else 0
        score += killip_points
        details.append(f"Killip Class II-IV: {'Yes' if killip_ii_or_higher else 'No'} (Indicators: {', '.join(killip_indicators) if killip_indicators else 'None'}) -> {killip_points} points")

        # 6. Weight < 67 kg
        if weight is not None:
            weight_points = 1 if weight < 67 else 0
        else:
            weight_points = 0
        score += weight_points
        details.append(f"Weight: {weight} kg ({'<67' if weight is not None and weight < 67 else '>=67' if weight is not None else 'N/A'}) -> {weight_points} points")

        # 7. Anterior ST elevation or LBBB
        anterior_stemi = any('anterior' in d and ('st-elevation' in d or 'st elevation' in d or 'stemi' in d or 'stelevation' in d) for d in diagnosis_names)
        lbbb = any('left bundle branch block' in d or 'lbbb' in d for d in diagnosis_names)
        anterior_or_lbbb = anterior_stemi or lbbb
        anterior_points = 1 if anterior_or_lbbb else 0
        score += anterior_points
        details.append(f"Anterior ST Elevation or LBBB: {'Yes' if anterior_or_lbbb else 'No'} -> {anterior_points} points")

        # 8. Time to treatment > 4 hours
        time_to_treatment_gt_4h = False
        onset_hours = None
        time_match = re.search(r'(\d+\.?\d*)\s*(?:hours?|hrs?|h)\s*(?:prior|before|ago|pre)', present_illness)
        if time_match:
            onset_hours = float(time_match.group(1))
            time_to_treatment_gt_4h = onset_hours > 4
        else:
            time_match2 = re.search(r'(\d+\.?\d*)\s*(?:hours?|hrs?|h)', present_illness)
            if time_match2:
                onset_hours = float(time_match2.group(1))
                time_to_treatment_gt_4h = onset_hours > 4

        time_points = 1 if time_to_treatment_gt_4h else 0
        score += time_points
        details.append(f"Time to Treatment > 4h: {'Yes' if time_to_treatment_gt_4h else 'No'} (onset ~{onset_hours}h) -> {time_points} points")

        # --- Step 6: Map score to 30-day mortality ---
        mortality_map = {
            0: "1.1%", 1: "1.6%", 2: "2.2%", 3: "4.4%", 4: "8.2%",
            5: "13.7%", 6: "19.2%", 7: "26.8%", 8: "35.9%", 9: "46.7%",
            10: "59.6%", 11: ">65%", 12: ">65%", 13: ">65%", 14: ">65%"
        }
        mortality = mortality_map.get(score, ">65%")

        # Risk category
        if score <= 3:
            risk_category = "Low risk"
        elif score <= 6:
            risk_category = "Intermediate risk"
        else:
            risk_category = "High risk"

        # --- Step 7: Output results ---
        print("=" * 60)
        print("TIMI Risk Score for STEMI")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Scoring Breakdown:")
        print("-" * 40)
        for detail in details:
            print(f"  {detail}")
        print()
        print(f"Total TIMI STEMI Score: {score}")
        print(f"30-Day Mortality Risk: {mortality}")
        print(f"Risk Category: {risk_category}")
        print()
        if score >= 7:
            print("RECOMMENDATION: High risk. Intensive monitoring post-reperfusion.")
            print("Consider aggressive supportive care and close ICU monitoring.")
            print("Discuss guarded prognosis with patient and family.")
        elif score >= 4:
            print("RECOMMENDATION: Intermediate risk. Close monitoring post-reperfusion.")
            print("Consider ICU or step-down unit. Monitor for complications.")
            print("Discuss moderate risk with patient and family.")
        else:
            print("RECOMMENDATION: Lower risk. Standard post-STEMI monitoring.")
            print("Monitor for complications; risk is not zero.")
        print("=" * 60)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='Calculate TIMI Risk Score for STEMI'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database'
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
