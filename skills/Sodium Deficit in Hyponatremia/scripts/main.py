#!/usr/bin/env python3
"""
Sodium Deficit in Hyponatremia Calculator

Calculates the total body sodium deficit (or excess) based on the difference
between the target and current sodium levels, accounting for total body water.
Includes sodium correction for hyperglycemia.

Usage:
    python main.py --patient_id <PATIENT_ID> [--target_sodium 140]
"""

import os
import sys
import json
import argparse
import asyncio
import re
from datetime import datetime
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the MCP SQL result into a list of row dicts."""
    if isinstance(raw_result, str):
        try:
            raw_result = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []

    if not isinstance(raw_result, list):
        if isinstance(raw_result, dict):
            raw_result = [raw_result]
        else:
            return []

    if len(raw_result) > 0 and isinstance(raw_result[0], dict):
        if "result" in raw_result[0] and "sql_id" in raw_result[0]:
            inner = raw_result[0]["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, dict):
                return [inner]
            return []
        elif "result" in raw_result[0] and isinstance(raw_result[0]["result"], list):
            return raw_result[0]["result"]
        else:
            return raw_result

    return raw_result


def parse_numeric(val):
    """Parse a numeric value that may contain units (e.g., '12.5 kg', '95 cm')."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = re.sub(r'[^\d.\-]', '', str(val).strip())
    if cleaned:
        try:
            return float(cleaned)
        except (ValueError, TypeError):
            return None
    return None


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient demographics, weight, height, and lab values from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {"patient_id": patient_id}

    # 1. Get patient demographics (gender, birth_date)
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )
    demo_rows = parse_sql_result(demo_result)
    if demo_rows and len(demo_rows) > 0:
        row = demo_rows[0]
        if isinstance(row, dict):
            data["gender"] = row.get("gender", None)
            data["birth_date"] = row.get("birth_date", None)

    # 1a. Check if patient is in Pediatrics department
    dept_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT admission_dept_name, current_dept_name FROM visit_inpatient WHERE patient_id = '{patient_id}' AND (is_valid = true OR is_valid IS NULL) ORDER BY admission_time DESC LIMIT 1"
        }
    )
    dept_rows = parse_sql_result(dept_result)
    if dept_rows and len(dept_rows) > 0:
        row = dept_rows[0]
        if isinstance(row, dict):
            dept = str(row.get("admission_dept_name", "")) + " " + str(row.get("current_dept_name", ""))
            data["department"] = row.get("admission_dept_name") or row.get("current_dept_name")
            if "pediatric" in dept.lower() or "\u513f\u79d1" in dept or "\u5c0f\u513f" in dept:
                data["is_pediatric_dept"] = True

    # 1b. If birth_date is null, try visit_inpatient for patient_age
    if data.get("birth_date") is None:
        visit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_age, patient_age_unit FROM visit_inpatient WHERE patient_id = '{patient_id}' AND (is_valid = true OR is_valid IS NULL) ORDER BY admission_time DESC LIMIT 1"
            }
        )
        visit_rows = parse_sql_result(visit_result)
        if visit_rows and len(visit_rows) > 0:
            row = visit_rows[0]
            if isinstance(row, dict):
                age_val = row.get("patient_age", None)
                age_unit = row.get("patient_age_unit", None)
                if age_val is not None:
                    try:
                        age_num = float(str(age_val).strip())
                        if age_unit and ("month" in str(age_unit).lower() or "\u6708" in str(age_unit)):
                            age_num = age_num / 12.0
                        elif age_unit and ("day" in str(age_unit).lower() or "\u65e5" in str(age_unit) or "\u5929" in str(age_unit)):
                            age_num = age_num / 365.25
                        today = datetime.now().date()
                        est_year = today.year - int(age_num)
                        data["birth_date"] = f"{est_year}-01-01"
                        data["age_extracted_from_visit"] = True
                    except (ValueError, TypeError):
                        pass

    # 1c. If still null, try examination_report for patient_age
    if data.get("birth_date") is None:
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT patient_age, patient_age_unit FROM examination_report WHERE patient_id = '{patient_id}' AND (is_valid = true OR is_valid IS NULL) AND patient_age IS NOT NULL LIMIT 1"
            }
        )
        exam_rows = parse_sql_result(exam_result)
        if exam_rows and len(exam_rows) > 0:
            row = exam_rows[0]
            if isinstance(row, dict):
                age_val = row.get("patient_age", None)
                age_unit = row.get("patient_age_unit", None)
                if age_val is not None:
                    try:
                        age_num = float(str(age_val).strip())
                        if age_unit and ("month" in str(age_unit).lower() or "\u6708" in str(age_unit)):
                            age_num = age_num / 12.0
                        elif age_unit and ("day" in str(age_unit).lower() or "\u65e5" in str(age_unit) or "\u5929" in str(age_unit)):
                            age_num = age_num / 365.25
                        today = datetime.now().date()
                        est_year = today.year - int(age_num)
                        data["birth_date"] = f"{est_year}-01-01"
                        data["age_extracted_from_exam"] = True
                    except (ValueError, TypeError):
                        pass

    # 1d. If still null, try admission_record document_content
    if data.get("birth_date") is None:
        adm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT document_content FROM admission_record WHERE patient_id = '{patient_id}' AND (is_valid = true OR is_valid IS NULL) ORDER BY record_time ASC LIMIT 1"
            }
        )
        adm_rows = parse_sql_result(adm_result)
        if adm_rows and len(adm_rows) > 0:
            row = adm_rows[0]
            if isinstance(row, dict):
                doc = row.get("document_content", "")
                if doc:
                    age_match = re.search(r'(\d+)[-_\s]year[-_\s]old', doc, re.IGNORECASE)
                    if age_match:
                        extracted_age = int(age_match.group(1))
                        today = datetime.now().date()
                        est_year = today.year - extracted_age
                        data["birth_date"] = f"{est_year}-01-01"
                        data["age_extracted_from_note"] = True

    # 2. Get weight and height from vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT weight, height FROM vital_signs WHERE patient_id = '{patient_id}' AND (weight IS NOT NULL OR height IS NOT NULL) ORDER BY measure_time DESC LIMIT 1"
        }
    )
    vitals_rows = parse_sql_result(vitals_result)
    if vitals_rows and len(vitals_rows) > 0:
        row = vitals_rows[0]
        if isinstance(row, dict):
            w = row.get("weight", None)
            data["weight_kg"] = parse_numeric(w)
            h = row.get("height", None)
            data["height_cm"] = parse_numeric(h)

    # 3. Get lab values (Sodium, Glucose, BUN)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, report_time, sample_name
                       FROM laboratory_result
                       WHERE patient_id = '{patient_id}'
                       AND (is_valid = true OR is_valid IS NULL)
                       AND (test_item_name ILIKE '%sodium%'
                            OR test_item_name ILIKE '%Sodium%'
                            OR test_item_name ILIKE '%\u94a0%'
                            OR test_item_name ILIKE '%glucose%'
                            OR test_item_name ILIKE '%Glucose%'
                            OR test_item_name ILIKE '%\u8840\u7cd6%'
                            OR test_item_name ILIKE '%\u8461\u8404\u7cd6%'
                            OR test_item_name ILIKE '%BUN%'
                            OR test_item_name ILIKE '%urea%'
                            OR test_item_name ILIKE '%\u5c3f\u7d20%')
                       AND (sample_name IS NULL OR sample_name NOT ILIKE '%urine%')
                       AND test_item_name NOT ILIKE '%urine%'
                       AND test_item_name NOT ILIKE '%urinary%'
                       ORDER BY report_time DESC LIMIT 20"""
        }
    )
    lab_rows = parse_sql_result(lab_result)

    sodium_values = []
    glucose_values = []
    bun_values = []

    for row in lab_rows:
        if isinstance(row, dict):
            name = row.get("test_item_name", "")
            value = row.get("test_result", "")
            report_time = row.get("report_time", "")
            try:
                val = float(value)
            except (ValueError, TypeError):
                continue

            name_lower = name.lower()
            if ("sodium" in name_lower or "\u94a0" in name) and "urine" not in name_lower and "urinary" not in name_lower:
                sodium_values.append((report_time, val, row.get("unit", "mEq/L")))
            elif ("glucose" in name_lower or "\u8840\u7cd6" in name or "\u8461\u8404\u7cd6" in name):
                glucose_values.append((report_time, val, row.get("unit", "mg/dL")))
            elif ("bun" in name_lower or "urea" in name_lower or "\u5c3f\u7d20" in name):
                bun_values.append((report_time, val, row.get("unit", "mg/dL")))

    # Use most recent serum sodium
    if sodium_values:
        sodium_values.sort(key=lambda x: (x[0] is None, x[0] if x[0] is not None else ''), reverse=True)
        dated = [v for v in sodium_values if v[0] is not None]
        if dated:
            dated.sort(key=lambda x: x[0], reverse=True)
            data["sodium"] = dated[0][1]
            data["sodium_unit"] = dated[0][2]
            data["sodium_report_time"] = str(dated[0][0])
        else:
            data["sodium"] = sodium_values[0][1]
            data["sodium_unit"] = sodium_values[0][2]
            data["sodium_report_time"] = str(sodium_values[0][0])

    # Use most recent glucose
    if glucose_values:
        dated = [v for v in glucose_values if v[0] is not None]
        if dated:
            dated.sort(key=lambda x: x[0], reverse=True)
            data["glucose"] = dated[0][1]
            data["glucose_unit"] = dated[0][2]
        else:
            data["glucose"] = glucose_values[0][1]
            data["glucose_unit"] = glucose_values[0][2]

    # Use most recent BUN
    if bun_values:
        dated = [v for v in bun_values if v[0] is not None]
        if dated:
            dated.sort(key=lambda x: x[0], reverse=True)
            data["bun"] = dated[0][1]
            data["bun_unit"] = dated[0][2]
        else:
            data["bun"] = bun_values[0][1]
            data["bun_unit"] = bun_values[0][2]

    await manager.cleanup()
    return data


def calculate_age(birth_date) -> int:
    """Calculate age from birth_date string or date object."""
    if birth_date is None:
        return None
    if isinstance(birth_date, str):
        birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
    today = datetime.now().date()
    age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
    return age


def calculate_tbw(gender: str, age: int, weight_kg: float, height_cm: float = None) -> tuple:
    """Calculate Total Body Water with pediatric support.

    Returns: (tbw_value, method_string)
    """
    is_male = gender is not None and gender.lower() in ("male", "m", "\u7537")

    # Pediatric TBW fractions
    if age is not None and age < 18:
        if age < 1:
            tbw = 0.70 * weight_kg
            method = "Pediatric (infant < 1yr): 0.70 x weight"
        elif age <= 12:
            tbw = 0.65 * weight_kg
            method = "Pediatric (child 1-12yr): 0.65 x weight"
        else:
            tbw = 0.60 * weight_kg
            method = "Pediatric (adolescent 13-17yr): 0.60 x weight"
        return tbw, method

    # Adult: Watson formula if height available
    if height_cm is not None and height_cm > 0:
        if is_male:
            tbw = 2.447 - (0.09156 * age) + (0.1074 * height_cm) + (0.3362 * weight_kg)
        else:
            tbw = -2.097 + (0.1069 * height_cm) + (0.2466 * weight_kg)
        return max(tbw, 0), "Watson formula"
    else:
        # Fallback to simplified fraction if height not available
        if is_male:
            if age is not None and age >= 65:
                return 0.5 * weight_kg, "Simplified fraction (elderly male): 0.50 x weight"
            else:
                return 0.6 * weight_kg, "Simplified fraction (adult male): 0.60 x weight"
        else:
            if age is not None and age >= 65:
                return 0.45 * weight_kg, "Simplified fraction (elderly female): 0.45 x weight"
            else:
                return 0.5 * weight_kg, "Simplified fraction (adult female): 0.50 x weight"


def calculate_sodium_deficit(data: dict, target_na: float = 140.0) -> dict:
    """Calculate sodium deficit (or excess) and fluid replacement volumes."""
    measured_na = data.get("sodium")
    glucose = data.get("glucose")
    weight = data.get("weight_kg")
    height = data.get("height_cm")
    gender = data.get("gender", "Male")
    age = calculate_age(data.get("birth_date"))

    # If age is still unknown, infer from context
    is_pediatric_unknown_age = False
    if age is None:
        if data.get("is_pediatric_dept"):
            age = 3
            is_pediatric_unknown_age = True
        else:
            age = 65  # conservative default for adults

    results = {
        "patient_id": data["patient_id"],
        "weight_kg": weight,
        "height_cm": height,
        "gender": gender,
        "age": age,
        "age_inferred": is_pediatric_unknown_age or data.get("age_extracted_from_visit") or data.get("age_extracted_from_exam") or data.get("age_extracted_from_note"),
        "measured_sodium": measured_na,
        "glucose_mg_dL": glucose,
        "target_sodium": target_na,
    }

    # Step 1: Correct sodium for hyperglycemia
    if glucose and glucose > 100:
        correction = 1.6 * ((glucose - 100) / 100)
        corrected_na = measured_na + correction
        results["sodium_correction_applied"] = round(correction, 1)
    else:
        corrected_na = measured_na
        results["sodium_correction_applied"] = 0
    results["corrected_sodium"] = round(corrected_na, 1)

    # Step 2: Calculate TBW with pediatric support
    # For obese patients (BMI > 30 or actual weight > 130% IBW), use adjusted body weight
    ibw = None
    adjbw = None
    dosing_weight = weight
    weight_used = "actual body weight"

    if height and weight:
        height_inches = height / 2.54
        is_male = gender is not None and gender.lower() in ("male", "m", "\u7537")
        if is_male:
            ibw = 50 + 2.3 * (height_inches - 60)
        else:
            ibw = 45.5 + 2.3 * (height_inches - 60)
        ibw = max(ibw, 0)

        bmi = weight / ((height / 100) ** 2) if height > 0 else 0

        if ibw > 0 and (bmi > 30 or weight > 1.3 * ibw):
            adjbw = ibw + 0.4 * (weight - ibw)
            dosing_weight = adjbw
            weight_used = f"adjusted body weight ({adjbw:.1f} kg, BMI={bmi:.1f}, IBW={ibw:.1f} kg)"

    tbw, tbw_method = calculate_tbw(gender, age, dosing_weight, height)
    results["tbw_method"] = f"{tbw_method} using {weight_used}"
    results["tbw_L"] = round(tbw, 2)
    results["ibw_kg"] = round(ibw, 1) if ibw else None
    results["adjbw_kg"] = round(adjbw, 1) if adjbw else None
    results["dosing_weight_kg"] = round(dosing_weight, 1)

    # Step 3: Calculate sodium deficit
    # Na Deficit = TBW x (Target Na - Corrected Na)
    # Positive = sodium needed (hyponatremia)
    # Negative = sodium excess (hypernatremia)
    na_deficit = tbw * (target_na - corrected_na)
    results["sodium_deficit_mEq"] = round(na_deficit, 1)

    if na_deficit >= 0:
        # Hyponatremia: positive deficit - need sodium
        results["status"] = "HYPONATREMIA"
        results["sodium_excess_mEq"] = None

        # Convert to fluid volumes
        # Isotonic saline (0.9% NaCl): 154 mEq/L Na
        isotonic_volume_L = na_deficit / 154.0
        results["isotonic_saline_volume_L"] = round(isotonic_volume_L, 2)

        # Hypertonic saline (3% NaCl): 513 mEq/L Na
        hypertonic_volume_mL = (na_deficit / 513.0) * 1000
        results["hypertonic_saline_volume_mL"] = round(hypertonic_volume_mL, 1)

        # Safe correction: replace at rate to raise Na by target amount
        # For chronic hyponatremia: max 8 mEq/L per 24h (or 10 for severe)
        max_correction_24h = 8  # conservative for chronic
        na_to_correct_24h = min(abs(corrected_na - target_na), max_correction_24h)
        deficit_to_correct_24h = tbw * na_to_correct_24h
        results["max_safe_correction_24h_mEq_L"] = max_correction_24h
        results["na_to_correct_first_24h"] = round(na_to_correct_24h, 1)
        results["deficit_to_correct_first_24h_mEq"] = round(deficit_to_correct_24h, 1)
        results["isotonic_first_24h_L"] = round(deficit_to_correct_24h / 154.0, 2)
        results["hypertonic_first_24h_mL"] = round((deficit_to_correct_24h / 513.0) * 1000, 1)
    else:
        # Hypernatremia: negative deficit (sodium excess)
        results["status"] = "HYPERNATREMIA"
        results["sodium_excess_mEq"] = round(abs(na_deficit), 1)
        results["isotonic_saline_volume_L"] = None
        results["hypertonic_saline_volume_mL"] = None

        # Free water deficit calculation
        fwd = tbw * (corrected_na / target_na - 1)
        results["free_water_deficit_L"] = round(fwd, 2)
        results["free_water_deficit_mL"] = round(fwd * 1000, 0)

        # Safe correction limits for hypernatremia
        max_na_decrease_24h = 10  # mEq/L per 24h
        results["max_safe_na_decrease_24h_mEq_L"] = max_na_decrease_24h
        results["target_na_24h"] = round(corrected_na - max_na_decrease_24h, 1)
        results["target_na_48h"] = round(corrected_na - 2 * max_na_decrease_24h, 1)

        # Replacement strategy
        half_fwd = fwd / 2
        results["free_water_first_24h_L"] = round(half_fwd, 2)
        results["free_water_first_24h_mL"] = round(half_fwd * 1000, 0)
        results["free_water_first_24h_rate_mL_hr"] = round(half_fwd * 1000 / 24, 1)
        results["free_water_next_24h_L"] = round(half_fwd, 2)
        results["free_water_next_24h_mL"] = round(half_fwd * 1000, 0)
        results["free_water_next_24h_rate_mL_hr"] = round(half_fwd * 1000 / 24, 1)

    return results


def format_output(results: dict) -> str:
    """Format the results for display."""
    lines = []
    lines.append("=" * 60)
    lines.append("SODIUM DEFICIT IN HYPONATREMIA")
    lines.append("=" * 60)
    lines.append(f"Patient ID:       {results['patient_id']}")
    lines.append(f"Weight:           {results['weight_kg']} kg")
    if results.get('height_cm'):
        lines.append(f"Height:           {results['height_cm']} cm")
    lines.append(f"Gender:           {results['gender']}")
    lines.append(f"Age:              {results['age']} years" + (" (inferred)" if results.get('age_inferred') else ""))
    lines.append("-")
    lines.append(f"Measured Na:      {results['measured_sodium']} mEq/L")
    lines.append(f"Glucose:          {results['glucose_mg_dL']} mg/dL")
    if results.get('sodium_correction_applied', 0) > 0:
        lines.append(f"Na Correction:    +{results['sodium_correction_applied']} mEq/L (1.6 per 100 mg/dL >100)")
    lines.append(f"Corrected Na:     {results['corrected_sodium']} mEq/L")
    lines.append(f"Target Na:        {results['target_sodium']} mEq/L")
    lines.append("-")
    lines.append(f"TBW Method:       {results['tbw_method']}")
    lines.append(f"Total Body Water: {results['tbw_L']} L")
    lines.append("-")

    if results['status'] == 'HYPONATREMIA':
        lines.append(f"*** STATUS: HYPONATREMIA ***")
        lines.append(f"Sodium Deficit:   {results['sodium_deficit_mEq']} mEq")
        if results.get('isotonic_saline_volume_L') is not None:
            lines.append(f"Isotonic Saline:  {results['isotonic_saline_volume_L']} L (0.9% NaCl, 154 mEq/L)")
        if results.get('hypertonic_saline_volume_mL') is not None:
            lines.append(f"Hypertonic Saline: {results['hypertonic_saline_volume_mL']} mL (3% NaCl, 513 mEq/L)")
        lines.append("=")
        lines.append("SAFE CORRECTION STRATEGY")
        lines.append("=" * 60)
        lines.append(f"Max safe correction: {results.get('max_safe_correction_24h_mEq_L', 8)} mEq/L per 24h")
        lines.append(f"Na to correct first 24h: {results.get('na_to_correct_first_24h', 'N/A')} mEq/L")
        lines.append(f"Deficit to correct first 24h: {results.get('deficit_to_correct_first_24h_mEq', 'N/A')} mEq")
        if results.get('isotonic_first_24h_L') is not None:
            lines.append(f"Isotonic saline first 24h: {results['isotonic_first_24h_L']} L")
        if results.get('hypertonic_first_24h_mL') is not None:
            lines.append(f"Hypertonic saline first 24h: {results['hypertonic_first_24h_mL']} mL")
    else:
        lines.append(f"*** STATUS: HYPERNATREMIA (Sodium Excess) ***")
        lines.append(f"Sodium Excess:    {results['sodium_excess_mEq']} mEq")
        lines.append(f"Free Water Deficit: {results.get('free_water_deficit_L', 'N/A')} L ({results.get('free_water_deficit_mL', 0):.0f} mL)")
        lines.append("=")
        lines.append("FREE WATER REPLACEMENT STRATEGY")
        lines.append("=" * 60)
        lines.append(f"Max safe Na decrease: {results.get('max_safe_na_decrease_24h_mEq_L', 10)} mEq/L per 24h")
        lines.append(f"Target Na at 24h: ~{results.get('target_na_24h', 'N/A')} mEq/L")
        lines.append(f"Target Na at 48h: ~{results.get('target_na_48h', 'N/A')} mEq/L")
        lines.append(f"First 24h:  {results.get('free_water_first_24h_L', 'N/A')} L ({results.get('free_water_first_24h_mL', 0):.0f} mL) at {results.get('free_water_first_24h_rate_mL_hr', 'N/A')} mL/hr")
        lines.append(f"Next 24-48h: {results.get('free_water_next_24h_L', 'N/A')} L ({results.get('free_water_next_24h_mL', 0):.0f} mL) at {results.get('free_water_next_24h_rate_mL_hr', 'N/A')} mL/hr")

    lines.append("=" * 60)
    lines.append("")
    if results['status'] == 'HYPERNATREMIA':
        lines.append("Note: Corrected Na reveals HYPERNATREMIA despite normal-appearing")
        lines.append("measured Na. This is classic in HHS — glucose-induced dilutional")
        lines.append("hyponatremia masks underlying free water deficit.")
        lines.append("Replace free water using D5W or enteral water. Monitor Na q2-4h.")
        lines.append("Do NOT exceed 10 mEq/L Na decrease per 24h (cerebral edema risk).")
        lines.append("Add maintenance fluids + replace ongoing losses IN ADDITION.")
    else:
        lines.append("Note: For symptomatic severe hyponatremia, use hypertonic saline (3%)")
        lines.append("in small boluses. For chronic hyponatremia, limit correction to")
        lines.append("8 mEq/L per 24h to avoid osmotic demyelination syndrome.")
        lines.append("Add maintenance fluids + replace ongoing losses IN ADDITION.")
    return "\n".join(lines)


async def main():
    parser = argparse.ArgumentParser(description="Sodium Deficit in Hyponatremia")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--target_sodium", type=float, default=140.0, help="Target sodium (mEq/L, default 140)")
    args = parser.parse_args()

    # Fetch patient data
    data = await get_patient_data(args.patient_id)

    # Validate required fields
    if not data.get("weight_kg"):
        print("ERROR: Weight is required for calculation.")
        return
    if not data.get("sodium"):
        print("ERROR: Sodium is required for calculation.")
        return

    # Calculate sodium deficit
    results = calculate_sodium_deficit(data, target_na=args.target_sodium)

    # Display results
    output = format_output(results)
    print(output)

    # Also output JSON
    print("\nJSON_OUTPUT:")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    asyncio.run(main())