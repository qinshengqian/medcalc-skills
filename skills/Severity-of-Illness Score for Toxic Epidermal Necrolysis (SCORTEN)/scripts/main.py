#!/usr/bin/env python3
"""
SCORTEN (Severity-of-Illness Score for Toxic Epidermal Necrolysis) Calculator

Calculates the SCORTEN score and estimated mortality for patients with
suspected SJS/TEN based on 7 independent risk factors.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import os
import asyncio
from datetime import datetime, date
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for all SCORTEN parameters."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {"patient_id": patient_id}

    # 1. Query patient demographics (age)
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, gender, birth_date
                FROM patient_information
                WHERE patient_id = '{patient_id}'
            """
        }
    )
    age_rows = json.loads(age_result)
    if age_rows and age_rows[0].get("result"):
        patient_info = age_rows[0]["result"]
        if isinstance(patient_info, list) and len(patient_info) > 0:
            birth_date = patient_info[0].get("birth_date")
            if birth_date:
                try:
                    if isinstance(birth_date, str):
                        birth = datetime.strptime(birth_date, "%Y-%m-%d").date()
                    else:
                        birth = birth_date
                    data["age"] = (date.today() - birth).days // 365
                except (ValueError, TypeError):
                    data["age"] = None
            else:
                data["age"] = None

    # Fallback: query patient_age from visit_inpatient if age not found
    if data.get("age") is None:
        age_fallback_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT patient_age, patient_age_unit
                    FROM visit_inpatient
                    WHERE patient_id = '{patient_id}'
                    AND is_valid = true
                    LIMIT 1
                """
            }
        )
        age_fallback_rows = json.loads(age_fallback_result)
        if age_fallback_rows and age_fallback_rows[0].get("result"):
            age_fallback_info = age_fallback_rows[0]["result"]
            if isinstance(age_fallback_info, list) and len(age_fallback_info) > 0:
                age_val = age_fallback_info[0].get("patient_age")
                age_unit = (age_fallback_info[0].get("patient_age_unit") or "").lower()
                if age_val is not None:
                    try:
                        age_int = int(age_val)
                        if "year" in age_unit or ("month" not in age_unit and "day" not in age_unit):
                            data["age"] = age_int
                    except (ValueError, TypeError):
                        pass

    # 2. Query vital signs (heart rate)
    hr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, heart_rate, pulse
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                AND (heart_rate IS NOT NULL OR pulse IS NOT NULL)
                ORDER BY measure_time DESC
                LIMIT 1
            """
        }
    )
    hr_rows = json.loads(hr_result)
    if hr_rows and hr_rows[0].get("result"):
        hr_info = hr_rows[0]["result"]
        if isinstance(hr_info, list) and len(hr_info) > 0:
            hr_val = hr_info[0].get("heart_rate") or hr_info[0].get("pulse")
            try:
                data["heart_rate"] = float(hr_val) if hr_val else None
            except (ValueError, TypeError):
                data["heart_rate"] = None
    else:
        data["heart_rate"] = None

    # 3. Query laboratory results (BUN, glucose, bicarbonate)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND (
                    test_item_name ILIKE '%urea%'
                    OR test_item_name ILIKE '%BUN%'
                    OR test_item_name ILIKE '%glucose%'
                    OR test_item_name ILIKE '%bicarbonate%'
                    OR test_item_name ILIKE '%CO2%'
                    OR test_item_name ILIKE '%carbonate%'
                )
                ORDER BY report_time DESC
            """
        }
    )
    lab_rows = json.loads(lab_result)
    if lab_rows and lab_rows[0].get("result"):
        lab_info = lab_rows[0]["result"]
        if isinstance(lab_info, list):
            for item in lab_info:
                test_name = (item.get("test_item_name") or "").lower()
                test_val = item.get("test_result")
                test_unit = (item.get("unit") or "").lower()
                try:
                    val = float(test_val) if test_val else None
                except (ValueError, TypeError):
                    val = None

                if "urea" in test_name or "bun" in test_name:
                    # Convert urea (mmol/L) to BUN (mg/dL) if needed: BUN = Urea × 2.8
                    if val is not None and ("mmol" in test_unit or not test_unit):
                        data["bun"] = val * 2.8  # Convert mmol/L urea to mg/dL BUN
                        data["bun_unit"] = "mg/dL (converted from mmol/L)"
                    elif val is not None and "mg" in test_unit:
                        data["bun"] = val
                        data["bun_unit"] = "mg/dL"
                    else:
                        data["bun"] = val
                        data["bun_unit"] = test_unit
                elif "glucose" in test_name:
                    # Convert glucose (mmol/L) to mg/dL if needed: Glucose mg/dL = mmol/L × 18.0
                    if val is not None and ("mmol" in test_unit or not test_unit):
                        data["glucose"] = val * 18.0  # Convert mmol/L to mg/dL
                        data["glucose_unit"] = "mg/dL (converted from mmol/L)"
                    elif val is not None and "mg" in test_unit:
                        data["glucose"] = val
                        data["glucose_unit"] = "mg/dL"
                    else:
                        data["glucose"] = val
                        data["glucose_unit"] = test_unit
                elif "bicarbonate" in test_name or "co2" in test_name or "carbonate" in test_name:
                    data["bicarbonate"] = val
                    data["bicarbonate_unit"] = test_unit

    # 4. Query diagnostic records for malignancy
    malignancy_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, diagnosis_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                AND (
                    diagnosis_name ILIKE '%cancer%'
                    OR diagnosis_name ILIKE '%malign%'
                    OR diagnosis_name ILIKE '%neoplasm%'
                    OR diagnosis_name ILIKE '%tumor%'
                    OR diagnosis_name ILIKE '%carcinoma%'
                    OR diagnosis_name ILIKE '%lymphoma%'
                    OR diagnosis_name ILIKE '%leukemia%'
                )
            """
        }
    )
    malignancy_rows = json.loads(malignancy_result)
    if malignancy_rows and malignancy_rows[0].get("result"):
        malignancy_info = malignancy_rows[0]["result"]
        data["malignancy"] = isinstance(malignancy_info, list) and len(malignancy_info) > 0
    else:
        data["malignancy"] = False

    # 5. Query diagnostic records for epidermal detachment percentage
    detachment_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, diagnosis_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                AND (
                    diagnosis_name ILIKE '%epidermal%'
                    OR diagnosis_name ILIKE '%detachment%'
                    OR diagnosis_name ILIKE '%TBSA%'
                    OR diagnosis_name ILIKE '%skin loss%'
                    OR diagnosis_name ILIKE '%blistering%'
                )
            """
        }
    )
    detachment_rows = json.loads(detachment_result)
    if detachment_rows and detachment_rows[0].get("result"):
        detachment_info = detachment_rows[0]["result"]
        if isinstance(detachment_info, list) and len(detachment_info) > 0:
            # Try to extract percentage from diagnosis name
            import re
            for diag in detachment_info:
                diag_name = diag.get("diagnosis_name", "")
                match = re.search(r'(\d+(?:\.\d+)?)\s*%\s*(?:TBSA|tbsa|body surface)', diag_name)
                if match:
                    data["epidermal_detachment_pct"] = float(match.group(1))
                    break
                # Also look for patterns like "3% TBSA"
                match2 = re.search(r'(\d+(?:\.\d+)?)\s*%', diag_name)
                if match2 and ('detach' in diag_name.lower() or 'epiderm' in diag_name.lower() or 'tbsa' in diag_name.lower()):
                    data["epidermal_detachment_pct"] = float(match2.group(1))
                    break
            if "epidermal_detachment_pct" not in data:
                data["epidermal_detachment_pct"] = None
        else:
            data["epidermal_detachment_pct"] = None
    else:
        data["epidermal_detachment_pct"] = None

    # 6. Check admission record for additional context (past medical history for malignancy)
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, past_medical_history, present_illness
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                AND is_valid = true
                ORDER BY admission_time DESC
                LIMIT 1
            """
        }
    )
    admission_rows = json.loads(admission_result)
    if admission_rows and admission_rows[0].get("result"):
        admission_info = admission_rows[0]["result"]
        if isinstance(admission_info, list) and len(admission_info) > 0:
            pmh = (admission_info[0].get("past_medical_history") or "").lower()
            if not data.get("malignancy"):
                import re
                cancer_keywords = ["cancer", "malignan", "neoplasm", "tumor", "carcinoma", "lymphoma", "leukemia"]
                # Check for negation before cancer keywords
                for kw in cancer_keywords:
                    # Look for the keyword with potential negation within ~5 words before it
                    pattern = r'(?:no|not|without|denies?|negative|denied|absence of)\s+(?:\w+\s+){0,5}' + kw
                    negated = re.search(pattern, pmh)
                    if negated:
                        continue  # This is a negated mention, skip
                    if kw in pmh:
                        data["malignancy"] = True
                        break

    await manager.cleanup()
    return data


def calculate_scorten(data: dict) -> dict:
    """Calculate SCORTEN score and mortality estimate."""
    score = 0
    details = []

    # 1. Age >40
    age = data.get("age")
    if age is not None:
        age_point = 1 if age > 40 else 0
        score += age_point
        details.append({
            "factor": "Age >40 years",
            "value": age,
            "threshold": ">40",
            "points": age_point
        })
    else:
        details.append({
            "factor": "Age >40 years",
            "value": "Unknown",
            "threshold": ">40",
            "points": "Unable to assess"
        })

    # 2. Malignancy
    malignancy = data.get("malignancy", False)
    mal_point = 1 if malignancy else 0
    score += mal_point
    details.append({
        "factor": "Malignancy",
        "value": "Yes" if malignancy else "No",
        "threshold": "Present",
        "points": mal_point
    })

    # 3. Heart rate >120
    hr = data.get("heart_rate")
    if hr is not None:
        hr_point = 1 if hr > 120 else 0
        score += hr_point
        details.append({
            "factor": "Heart rate >120 bpm",
            "value": hr,
            "threshold": ">120",
            "points": hr_point
        })
    else:
        details.append({
            "factor": "Heart rate >120 bpm",
            "value": "Unknown",
            "threshold": ">120",
            "points": "Unable to assess"
        })

    # 4. BUN >28 mg/dL
    bun = data.get("bun")
    bun_unit = data.get("bun_unit", "")
    if bun is not None:
        bun_point = 1 if bun > 28 else 0
        score += bun_point
        bun_display = f"{bun:.1f} mg/dL"
        if "converted" in bun_unit:
            bun_display = f"{bun:.1f} mg/dL (converted from mmol/L)"
        details.append({
            "factor": "BUN >28 mg/dL",
            "value": bun_display,
            "threshold": ">28 mg/dL",
            "points": bun_point
        })
    else:
        details.append({
            "factor": "BUN >28 mg/dL",
            "value": "Unknown",
            "threshold": ">28",
            "points": "Unable to assess"
        })

    # 5. Glucose >252 mg/dL
    glucose = data.get("glucose")
    glucose_unit = data.get("glucose_unit", "")
    if glucose is not None:
        glucose_point = 1 if glucose > 252 else 0
        score += glucose_point
        glucose_display = f"{glucose:.1f} mg/dL"
        if "converted" in glucose_unit:
            glucose_display = f"{glucose:.1f} mg/dL (converted from mmol/L)"
        details.append({
            "factor": "Glucose >252 mg/dL",
            "value": glucose_display,
            "threshold": ">252 mg/dL",
            "points": glucose_point
        })
    else:
        details.append({
            "factor": "Glucose >252 mg/dL",
            "value": "Unknown",
            "threshold": ">252",
            "points": "Unable to assess"
        })

    # 6. Bicarbonate <20 mEq/L
    bicarb = data.get("bicarbonate")
    if bicarb is not None:
        bicarb_point = 1 if bicarb < 20 else 0
        score += bicarb_point
        details.append({
            "factor": "Bicarbonate <20 mEq/L",
            "value": bicarb,
            "threshold": "<20",
            "points": bicarb_point
        })
    else:
        details.append({
            "factor": "Bicarbonate <20 mEq/L",
            "value": "Unknown",
            "threshold": "<20",
            "points": "Unable to assess"
        })

    # 7. Epidermal detachment >10% BSA
    detach = data.get("epidermal_detachment_pct")
    if detach is not None:
        detach_point = 1 if detach > 10 else 0
        score += detach_point
        details.append({
            "factor": "Epidermal detachment >10% BSA",
            "value": detach,
            "threshold": ">10%",
            "points": detach_point
        })
    else:
        details.append({
            "factor": "Epidermal detachment >10% BSA",
            "value": "Unknown",
            "threshold": ">10%",
            "points": "Unable to assess"
        })

    # Mortality estimation based on SCORTEN
    mortality_map = {
        0: 3.2,
        1: 3.2,
        2: 12.1,
        3: 35.3,
        4: 58.3,
        5: 90.0,
        6: 90.0,
        7: 90.0
    }

    mortality_rate = mortality_map.get(score, None)

    if score <= 1:
        interpretation = "Low mortality risk. Standard ward monitoring may be appropriate, but close observation for progression is essential."
    elif score == 2:
        interpretation = "Moderate mortality risk. Enhanced monitoring recommended; consider step-down or intermediate care unit."
    elif score == 3:
        interpretation = "High mortality risk. ICU-level care strongly recommended. Consider specialist consultation and aggressive intervention."
    elif score == 4:
        interpretation = "Very high mortality risk. ICU care essential. Maximum supportive care and specialist intervention warranted."
    else:
        interpretation = "Extremely high mortality risk. ICU care mandatory. Aggressive supportive care, specialist consultation, and family discussion about prognosis."

    return {
        "scorten_score": score,
        "mortality_rate_pct": mortality_rate,
        "mortality_interpretation": interpretation,
        "factor_details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="SCORTEN Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    # Query patient data from EHR
    data = await query_patient_data(args.patient_id)

    # Calculate SCORTEN
    result = calculate_scorten(data)

    # Output as JSON
    output = {
        "patient_id": args.patient_id,
        "raw_data": data,
        "scorten_result": result
    }

    print(json.dumps(output, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
