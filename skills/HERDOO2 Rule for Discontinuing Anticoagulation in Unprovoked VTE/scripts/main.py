#!/usr/bin/env python3
"""
HERDOO2 Rule for Discontinuing Anticoagulation in Unprovoked VTE

Identifies low-risk women with unprovoked VTE who can safely
discontinue anticoagulation treatment.

Scoring:
  H - Hyperpigmentation, edema, or redness in either leg (post-thrombotic signs): +1
  E - Elevated D-dimer >= 250 µg/L FEU (while on anticoagulation): +1
  R - Right (age >= 65 years): +1
  D - BMI >= 30 kg/m² (obese): +1
  O - Older: already captured by age >= 65
  O - Older: already captured by age >= 65

Score 0-1: Low risk -> can safely discontinue anticoagulation
Score >= 2: High risk -> continue anticoagulation
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP SQL result into a list of row dictionaries."""
    if raw_result is None:
        return []
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            # Handle case where result is a string (e.g., "No results returned")
            if isinstance(inner, list):
                return inner
            else:
                return []
    if isinstance(parsed, list):
        # Check if all elements are dicts (row dictionaries)
        if all(isinstance(item, dict) for item in parsed):
            return parsed
        return []
    return []


def _is_negated(text, keyword):
    """Check if a keyword appears in a negated context in the text."""
    negation_words = ["no ", "not ", "without ", "negative for ",
                      "no evidence of ", "denies ", "denied ",
                      "absence of ", "free of "]
    idx = text.find(keyword)
    while idx != -1:
        prefix = text[max(0, idx - 30):idx]
        is_neg = any(neg in prefix for neg in negation_words)
        if not is_neg:
            return False
        idx = text.find(keyword, idx + len(keyword))
    return True


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant clinical data from the EHR for HERDOO2 scoring."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Get gender and age from patient_information and visit_inpatient
        pi_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT pi.gender, vi.patient_age, vi.patient_age_unit
                FROM patient_information pi
                LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
                WHERE pi.patient_id = '{patient_id}' AND pi.is_valid = true
                ORDER BY vi.admission_time DESC
                LIMIT 1
                """
            }
        )

        # 2. Get height and weight from vital_signs
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT height, weight, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND height IS NOT NULL AND weight IS NOT NULL
                ORDER BY measure_time DESC
                LIMIT 1
                """
            }
        )

        # 3. Get D-dimer results (latest = on anticoagulation for follow-up)
        ddimer_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_result, unit, report_time, test_item_name
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (test_item_name ILIKE '%d-dimer%' OR test_item_name ILIKE '%ddimer%'
                       OR test_item_name ILIKE '%d dimer%')
                ORDER BY report_time DESC
                LIMIT 5
                """
            }
        )

        # 4. Get admission records for post-thrombotic signs
        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT physical_examination, document_content, present_illness
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC
                LIMIT 5
                """
            }
        )

        # 5. Get examination reports for post-thrombotic signs
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_findings, exam_conclusion, intact_exam_report
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY exam_time DESC
                LIMIT 10
                """
            }
        )

        pi_rows = parse_mcp_result(pi_result)
        vs_rows = parse_mcp_result(vs_result)
        ddimer_rows = parse_mcp_result(ddimer_result)
        admit_rows = parse_mcp_result(admit_result)
        exam_rows = parse_mcp_result(exam_result)

        return {
            "patient_info": pi_rows,
            "vital_signs": vs_rows,
            "d_dimer": ddimer_rows,
            "admissions": admit_rows,
            "exams": exam_rows,
        }

    finally:
        await manager.cleanup()


def evaluate_gender(data):
    """Get patient gender."""
    for row in data.get("patient_info", []):
        gender = row.get("gender", "")
        if gender:
            return gender
    return None


def evaluate_age(data):
    """Evaluate age >= 65 (1 point)."""
    for row in data.get("patient_info", []):
        age = row.get("patient_age")
        age_unit = row.get("patient_age_unit", "years")
        if age is not None and age_unit == "years":
            age_int = int(age)
            if age_int >= 65:
                return 1, age_int
            else:
                return 0, age_int
    return None, None


def evaluate_bmi(data):
    """Evaluate BMI >= 30 kg/m² (1 point)."""
    for row in data.get("vital_signs", []):
        height_str = str(row.get("height", "")).strip()
        weight_str = str(row.get("weight", "")).strip()
        if height_str and weight_str and height_str != "None" and weight_str != "None":
            try:
                height_cm = float(re.sub(r'[^0-9.]', '', height_str))
                weight_kg = float(re.sub(r'[^0-9.]', '', weight_str))
                if height_cm > 0:
                    height_m = height_cm / 100.0
                    bmi = weight_kg / (height_m ** 2)
                    if bmi >= 30:
                        return 1, round(bmi, 1)
                    else:
                        return 0, round(bmi, 1)
            except (ValueError, ZeroDivisionError):
                pass
    return None, None


def evaluate_d_dimer(data):
    """Evaluate D-dimer >= 250 µg/L FEU while on anticoagulation (1 point).
    Uses the most recent D-dimer result, assumed to be during follow-up (on anticoagulation)."""
    d_dimer_rows = data.get("d_dimer", [])
    if d_dimer_rows:
        # Most recent D-dimer (first in the list since sorted DESC by report_time)
        row = d_dimer_rows[0]
        test_result = row.get("test_result", "")
        unit = row.get("unit", "")
        try:
            d_dimer_value = float(test_result)
            # Check if FEU units (µg/L or similar)
            is_feu = any(kw in unit.upper() for kw in ["FEU", "µG/L", "UG/L"]) or unit == "" or "µg/L" in unit
            if is_feu or "FEU" in str(row.get("test_item_name", "")).upper():
                if d_dimer_value >= 250:
                    return 1, d_dimer_value, unit
                else:
                    return 0, d_dimer_value, unit
        except (ValueError, TypeError):
            pass
    return None, None, None


def evaluate_post_thrombotic_signs(data):
    """Evaluate post-thrombotic signs: hyperpigmentation, edema, or redness in either leg (1 point)."""
    pts_keywords = [
        "hyperpigmentation", "hyperpigmented", "pigmentation",
        "post-thrombotic", "postthrombotic", "post thrombotic",
    ]
    leg_edema_keywords = [
        "leg swelling", "leg edema", "calf swelling", "calf edema",
        "ankle swelling", "ankle edema", "lower extremity edema",
        "unilateral swelling", "unilateral edema", "leg redness",
        "calf redness", "leg erythema", "calf erythema",
    ]

    # Collect all clinical texts
    texts = []
    for adm in data.get("admissions", []):
        for field in ["physical_examination", "document_content", "present_illness"]:
            text = str(adm.get(field, ""))
            if text and text != "None":
                texts.append(text.lower())

    for exam in data.get("exams", []):
        for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
            text = str(exam.get(field, ""))
            if text and text != "None":
                texts.append(text.lower())

    for text in texts:
        # Check for positive post-thrombotic signs
        for keyword in pts_keywords:
            if keyword in text and not _is_negated(text, keyword):
                return 1

        # Check for leg-specific edema/redness
        for keyword in leg_edema_keywords:
            if keyword in text and not _is_negated(text, keyword):
                return 1

    # Check for explicit absence of all PTS signs
    for text in texts:
        no_swelling = any(kw in text for kw in ["no swelling", "no edema", "no oedema",
                                                   "no unilateral leg swelling", "no leg swelling"])
        no_hyperpigmentation = any(kw in text for kw in ["no hyperpigmentation", "no pigmentation"])
        no_redness = any(kw in text for kw in ["no redness", "no erythema"])
        no_calf_tenderness = any(kw in text for kw in ["no calf tenderness", "no tenderness"])

        # If explicitly stated no post-thrombotic signs
        if no_swelling and (no_hyperpigmentation or no_redness or no_calf_tenderness):
            return 0

    # If no definitive evidence either way
    return None


def calculate_herdoo2(data):
    """Calculate the HERDOO2 score from patient data."""
    details = []
    score = 0

    # Gender
    gender = evaluate_gender(data)

    # 1. Post-thrombotic signs
    pts_result = evaluate_post_thrombotic_signs(data)
    if pts_result == 1:
        score += 1
        details.append("Post-thrombotic signs (H - Hyperpigmentation, Edema, or Redness): PRESENT (+1)")
    elif pts_result == 0:
        details.append("Post-thrombotic signs (H - Hyperpigmentation, Edema, or Redness): Absent (0)")
    else:
        details.append("Post-thrombotic signs (H - Hyperpigmentation, Edema, or Redness): Unknown - clinical assessment required")

    # 2. D-dimer while on anticoagulation
    ddimer_score, ddimer_value, ddimer_unit = evaluate_d_dimer(data)
    if ddimer_score is not None:
        score += ddimer_score
        if ddimer_score == 1:
            details.append(f"D-dimer on anticoagulation (E): {ddimer_value} {ddimer_unit} >= 250 µg/L FEU (+1)")
        else:
            details.append(f"D-dimer on anticoagulation (E): {ddimer_value} {ddimer_unit} < 250 µg/L FEU (0)")
    else:
        details.append("D-dimer on anticoagulation (E): Not available")

    # 3. BMI
    bmi_score, bmi_value = evaluate_bmi(data)
    if bmi_score is not None:
        score += bmi_score
        if bmi_score == 1:
            details.append(f"BMI (D): {bmi_value} kg/m² >= 30 (+1)")
        else:
            details.append(f"BMI (D): {bmi_value} kg/m² < 30 (0)")
    else:
        details.append("BMI (D): Cannot calculate - height/weight not available")

    # 4. Age >= 65
    age_score, age_value = evaluate_age(data)
    if age_score is not None:
        score += age_score
        if age_score == 1:
            details.append(f"Age (R/O): {age_value} >= 65 years (+1)")
        else:
            details.append(f"Age (R/O): {age_value} < 65 years (0)")
    else:
        details.append("Age (R/O): Not available")

    # Determine risk category
    gender_note = ""
    if gender and gender.lower() in ["male", "m"]:
        gender_note = "IMPORTANT: HERDOO2 rule applies to women only. Men with unprovoked VTE should continue anticoagulation indefinitely."
        risk_category = "High risk (male)"
        recurrence_risk = "Higher recurrence risk (all men considered high risk)"
        recommendation = "Continue anticoagulation indefinitely (HERDOO2 does not apply to men)"
    elif score <= 1:
        risk_category = "Low risk"
        recurrence_risk = "~3% per 100 patient-years"
        recommendation = "Can safely discontinue oral anticoagulation after discussion with patient"
    else:
        risk_category = "High risk"
        recurrence_risk = "Higher recurrence risk"
        recommendation = "Continue anticoagulation"

    return {
        "patient_id": data.get("patient_id", ""),
        "gender": gender,
        "age": age_value,
        "bmi": bmi_value,
        "d_dimer_on_anticoagulation": ddimer_value,
        "d_dimer_unit": ddimer_unit,
        "post_thrombotic_signs": pts_result,
        "herdoo2_score": score,
        "risk_category": risk_category,
        "recurrence_risk": recurrence_risk,
        "recommendation": recommendation,
        "details": details,
        "gender_note": gender_note,
    }


async def main_async(patient_id: str):
    """Main async entry point."""
    data = await fetch_patient_data(patient_id)
    data["patient_id"] = patient_id
    result = calculate_herdoo2(data)

    print("=" * 60)
    print("HERDOO2 Rule for Discontinuing Anticoagulation")
    print("  in Unprovoked VTE")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print(f"Gender: {result['gender']}")
    print(f"Age: {result['age']} years" if result['age'] else "Age: N/A")
    print(f"BMI: {result['bmi']} kg/m²" if result['bmi'] else "BMI: N/A")
    print(f"D-dimer (on anticoagulation): {result['d_dimer_on_anticoagulation']} {result['d_dimer_unit']}" if result['d_dimer_on_anticoagulation'] else "D-dimer (on anticoagulation): N/A")
    pts_display = {True: "Present", False: "Absent", None: "Unknown"}.get(result['post_thrombotic_signs'], "Unknown")
    print(f"Post-thrombotic signs: {pts_display}")
    print("-" * 60)
    print("Scoring Details:")
    for detail in result["details"]:
        print(f"  - {detail}")
    print("-" * 60)
    print(f"HERDOO2 Score: {result['herdoo2_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Recurrence Risk: {result['recurrence_risk']}")
    print(f"Recommendation: {result['recommendation']}")
    if result.get("gender_note"):
        print(f"\nNote: {result['gender_note']}")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="HERDOO2 Rule for Discontinuing Anticoagulation in Unprovoked VTE"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
