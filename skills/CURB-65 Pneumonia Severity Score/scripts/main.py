#!/usr/bin/env python3
"""
CURB-65 Pneumonia Severity Score Calculator

Calculates the CURB-65 score for a given patient using EHR data.
Data sources:
  - Age: examination_report.patient_age or visit_inpatient.patient_age
  - Respiratory rate: vital_signs.breathe
  - Blood pressure: vital_signs.systolic_pressure, vital_signs.diastolic_pressure
  - Confusion: admission_record.physical_examination or admission_record.present_illness
  - BUN/Urea: laboratory_result (test_item_name containing 'urea', 'BUN', or '尿素')
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the result from manager.execute into a list of row dicts."""
    if raw_result is None:
        return []
    # If it's a string, parse as JSON
    if isinstance(raw_result, str):
        parsed = json.loads(raw_result)
    elif isinstance(raw_result, dict):
        parsed = raw_result
    else:
        return []

    # The result may be wrapped in a list with {"sql_id": ..., "result": [...]}
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        return parsed  # Already a list of row dicts

    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all necessary patient data from the EHR database."""
    data = {}

    # 1. Get age from examination_report
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    age_rows = parse_sql_result(age_result)
    if age_rows:
        row = age_rows[0]
        age = row.get("patient_age")
        age_unit = row.get("patient_age_unit", "years")
        if age is not None and age_unit in ("years", "岁"):
            data["age"] = int(age)

    # If age not found in examination_report, try visit_inpatient
    if "age" not in data:
        age_result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_age, patient_age_unit
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC NULLS LAST
                LIMIT 1
                """
            },
        )
        age_rows2 = parse_sql_result(age_result2)
        if age_rows2:
            row2 = age_rows2[0]
            age2 = row2.get("patient_age")
            age_unit2 = row2.get("patient_age_unit", "years")
            if age2 is not None and age_unit2 in ("years", "岁"):
                data["age"] = int(age2)

    # 2. Get vital signs (respiratory rate, blood pressure)
    # Use EARLIEST recorded vitals to capture initial presentation severity
    # (post-treatment values may underestimate severity)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breathe, systolic_pressure, diastolic_pressure, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time ASC NULLS LAST
            LIMIT 1
            """
        },
    )
    vs_rows = parse_sql_result(vs_result)
    if vs_rows:
        vs_row = vs_rows[0]

        # Parse respiratory rate
        breathe_str = vs_row.get("breathe", "")
        if breathe_str:
            rr_match = re.search(r'(\d+(?:\.\d+)?)', str(breathe_str))
            if rr_match:
                data["respiratory_rate"] = int(float(rr_match.group(1)))

        # Parse systolic BP
        sbp_str = vs_row.get("systolic_pressure", "")
        if sbp_str:
            sbp_match = re.search(r'(\d+(?:\.\d+)?)', str(sbp_str))
            if sbp_match:
                data["systolic_bp"] = int(float(sbp_match.group(1)))

        # Parse diastolic BP (may not always be available)
        dbp_str = vs_row.get("diastolic_pressure", "")
        if dbp_str:
            dbp_match = re.search(r'(\d+(?:\.\d+)?)', str(dbp_str))
            if dbp_match:
                data["diastolic_bp"] = int(float(dbp_match.group(1)))

    # 3. Get confusion status from admission_record
    confusion_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, intact_physical_examination, present_illness
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    data["confusion"] = False  # Default to no confusion
    conf_rows = parse_sql_result(confusion_result)
    if conf_rows:
        conf_row = conf_rows[0]

        combined_text = " ".join([
            str(conf_row.get("physical_examination", "") or ""),
            str(conf_row.get("intact_physical_examination", "") or ""),
            str(conf_row.get("present_illness", "") or ""),
        ]).lower()

        # Check for confusion indicators
        # Use regex word-boundary matching to avoid substring false positives
        # (e.g., 'oriented' should NOT match inside 'disoriented')
        confusion_patterns = [
            r'\bconfusion\b', r'\bconfused\b', r'\bdisoriented\b', r'\bdelirium\b',
            r'\baltered mental status\b', r'\blethargic\b', r'\bobtunded\b',
            r'\bstupor\b', r'\bcoma\b', r'gcs\s*<\s*15', r'\bglascow\s*<\s*15',
            r'\bdisorientation\b', r'\bdrowsy\b', r'\bconfusional\b',
            r'\bagitated\b',
        ]
        no_confusion_patterns = [
            r'\bno confusion\b', r'\balert and oriented\b', r'\boriented\b',
            r'\bno altered mental status\b', r'\bgcs\s*15\b', r'\bgcs\s*=\s*15\b',
            r'\bneurologic exam normal\b', r'\bneurological exam normal\b',
            r'\bmental status normal\b',
        ]

        has_no_confusion = any(re.search(p, combined_text) for p in no_confusion_patterns)
        has_confusion = any(re.search(p, combined_text) for p in confusion_patterns)

        # Also check for GCS numeric value < 15 (e.g., "gcs 14", "GCS: 13")
        gcs_match = re.search(r'gcs\s*[:=]?\s*(\d+)', combined_text)
        gcs_numeric_confusion = False
        if gcs_match:
            gcs_value = int(gcs_match.group(1))
            if 3 <= gcs_value < 15:
                gcs_numeric_confusion = True

        # Confusion is True if:
        # 1. Explicit confusion patterns found AND not contradicted by no-confusion patterns, OR
        # 2. GCS numeric value is < 15
        if (has_confusion and not has_no_confusion) or gcs_numeric_confusion:
            data["confusion"] = True

    # 4. Get BUN/Urea from laboratory_result
    bun_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (test_item_name ILIKE '%urea%'
                   OR test_item_name ILIKE '%BUN%'
                   OR test_item_name ILIKE '%blood urea%'
                   OR test_item_name ILIKE '%尿素%')
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        },
    )
    bun_rows = parse_sql_result(bun_result)
    if bun_rows:
        bun_row = bun_rows[0]
        test_result_str = bun_row.get("test_result", "")
        unit = bun_row.get("unit", "")
        if test_result_str:
            bun_match = re.search(r'(\d+(?:\.\d+)?)', str(test_result_str))
            if bun_match:
                bun_value = float(bun_match.group(1))
                # Convert to mg/dL if in mmol/L (1 mmol/L urea ≈ 2.8 mg/dL BUN)
                if "mmol" in str(unit).lower():
                    bun_value = bun_value * 2.8
                data["bun"] = bun_value
                data["bun_unit"] = "mg/dL"
                data["bun_original"] = f"{bun_row.get('test_result', '')} {unit}"

    return data


def calculate_curb65(age: int, bun: float, respiratory_rate: int,
                     systolic_bp: int, diastolic_bp: int = None,
                     confusion: bool = False,
                     diastolic_bp_unknown: bool = False) -> dict:
    """Calculate the CURB-65 score and determine risk category."""
    score = 0
    details = {}

    # C - Confusion
    confusion_point = 1 if confusion else 0
    details["confusion"] = {
        "value": confusion,
        "point": confusion_point,
        "reason": "New-onset confusion" if confusion else "No confusion (alert and oriented)"
    }
    score += confusion_point

    # U - Urea (BUN >= 19 mg/dL)
    bun_point = 1 if bun >= 19 else 0
    details["bun"] = {
        "value": bun,
        "threshold": 19,
        "point": bun_point,
        "reason": f"BUN >= 19 mg/dL" if bun_point else f"BUN < 19 mg/dL"
    }
    score += bun_point

    # R - Respiratory rate >= 30
    rr_point = 1 if respiratory_rate >= 30 else 0
    details["respiratory_rate"] = {
        "value": respiratory_rate,
        "threshold": 30,
        "point": rr_point,
        "reason": f"RR >= 30 breaths/min" if rr_point else f"RR < 30 breaths/min"
    }
    score += rr_point

    # B - Blood pressure (SBP < 90 or DBP <= 60)
    bp_low = systolic_bp < 90
    bp_low_reason = f"SBP {systolic_bp} < 90 mmHg"
    if diastolic_bp is not None:
        if diastolic_bp <= 60:
            bp_low = True
            bp_low_reason = f"DBP {diastolic_bp} <= 60 mmHg"
        elif systolic_bp < 90:
            bp_low_reason = f"SBP {systolic_bp} < 90 mmHg"
    bp_point = 1 if bp_low else 0
    bp_display = f"{systolic_bp}/{diastolic_bp}" if diastolic_bp is not None else f"{systolic_bp}/--"
    details["blood_pressure"] = {
        "value": bp_display,
        "point": bp_point,
        "reason": bp_low_reason if bp_point else f"SBP >= 90 and DBP > 60 mmHg"
    }
    score += bp_point

    # 65 - Age >= 65
    age_point = 1 if age >= 65 else 0
    details["age"] = {
        "value": age,
        "threshold": 65,
        "point": age_point,
        "reason": f"Age >= 65 years" if age_point else f"Age < 65 years"
    }
    score += age_point

    # Determine risk category and disposition
    if score == 0:
        risk_category = "Low"
        disposition = "Consider outpatient management"
        mortality = "0.7%"
    elif score == 1:
        risk_category = "Intermediate"
        disposition = "Consider short hospitalization or closely supervised outpatient treatment"
        mortality = "2.1%"
    elif score == 2:
        risk_category = "Intermediate-High"
        disposition = "Hospital admission required; consider short-stay unit"
        mortality = "9.2%"
    elif score == 3:
        risk_category = "High"
        disposition = "Hospital admission required; consider ICU assessment"
        mortality = "14.5%"
    else:  # 4-5
        risk_category = "Very High"
        disposition = "Hospital admission with ICU care; urgent assessment"
        mortality = "30-40%+"

    return {
        "score": score,
        "risk_category": risk_category,
        "disposition": disposition,
        "estimated_30_day_mortality": mortality,
        "details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="CURB-65 Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data from EHR
        data = await get_patient_data(args.patient_id, manager)

        # Validate required fields
        missing = []
        if "age" not in data:
            missing.append("age")
        if "bun" not in data:
            missing.append("bun")
        if "respiratory_rate" not in data:
            missing.append("respiratory_rate")
        if "systolic_bp" not in data:
            missing.append("systolic_bp")
        # diastolic_bp is optional - may not always be recorded

        if missing:
            print(f"ERROR: Missing required data fields: {', '.join(missing)}")
            sys.exit(1)

        # Calculate CURB-65 score
        result = calculate_curb65(
            age=data["age"],
            bun=data["bun"],
            respiratory_rate=data["respiratory_rate"],
            systolic_bp=data["systolic_bp"],
            diastolic_bp=data.get("diastolic_bp"),
            confusion=data.get("confusion", False)
        )

        # Output results
        print("=" * 60)
        print("CURB-65 Score for Pneumonia Severity")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print()
        print("Component Scores:")
        for component, info in result["details"].items():
            label = component.replace("_", " ").title()
            val_display = info["value"]
            if component == "bun":
                val_display = f"{info['value']} mg/dL (original: {data.get('bun_original', 'N/A')})"
            print(f"  {label}: {val_display} -> {info['point']} point ({info['reason']})")
        print()
        print(f"Total CURB-65 Score: {result['score']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Estimated 30-Day Mortality: {result['estimated_30_day_mortality']}")
        print(f"Disposition: {result['disposition']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())