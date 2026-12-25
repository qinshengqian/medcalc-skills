#!/usr/bin/env python3
"""
Nutrition Risk Screening 2002 (NRS-2002) Calculator

Screens hospitalized patients for nutritional risk based on:
- Nutritional status (weight loss, BMI, food intake)
- Disease severity (stress metabolism)
- Age adjustment (>=70 years)

A total score >= 3 indicates the patient is at nutritional risk.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP and return result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    # Debug: print the raw result type and content
    # The MCP result can come in various formats:
    # 1. A string containing JSON
    # 2. A dict with "result" key
    # 3. A list of dicts with "sql_id" and "result" keys

    parsed = None
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    elif isinstance(result, dict):
        parsed = result
    elif isinstance(result, list):
        parsed = result
    else:
        return []

    # Handle nested format: {"result": [{"sql_id": 0, "result": [{...}]}]}
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                return []
        if isinstance(inner, list) and len(inner) > 0:
            first_item = inner[0]
            if isinstance(first_item, dict) and "result" in first_item:
                rows = first_item["result"]
                if isinstance(rows, str):
                    try:
                        rows = json.loads(rows)
                    except json.JSONDecodeError:
                        return []
                return rows if isinstance(rows, list) else []
            else:
                # inner is the actual data rows
                return inner
        return []
    elif isinstance(parsed, list):
        # Handle format: [{"sql_id": 0, "result": [{...}]}]
        if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
            rows = parsed[0]["result"]
            if isinstance(rows, str):
                try:
                    rows = json.loads(rows)
                except json.JSONDecodeError:
                    return []
            return rows if isinstance(rows, list) else []
        # Maybe the list itself is the data rows
        return parsed
    else:
        return []


def safe_float(val, default=None):
    """Safely convert a value to float, stripping any non-numeric suffix/prefix (e.g. units)."""
    if val is None:
        return default
    try:
        s = str(val).strip()
        # Extract the leading numeric portion (including decimal point)
        m = re.match(r'^[+-]?(\d+\.?\d*)', s)
        if m:
            return float(m.group(1))
        return float(s)
    except (ValueError, TypeError):
        return default


def safe_int(val, default=None):
    """Safely convert a value to int."""
    if val is None:
        return default
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def calculate_bmi(weight_kg: float, height_cm: float) -> float:
    """Calculate BMI from weight in kg and height in cm."""
    height_m = height_cm / 100.0
    if height_m <= 0:
        return 0
    return weight_kg / (height_m ** 2)


def extract_weight_loss_info(text: str, current_weight_kg: float = None) -> dict:
    """Extract weight loss percentage and timeframe from clinical text.
    
    Handles both percentage-based (e.g., '5% weight loss over 3 months')
    and kg-based (e.g., '4 kg weight loss over 3 months') descriptions.
    For kg-based loss, converts to percentage using current_weight_kg.
    """
    info = {"percent_lost": None, "timeframe_months": None, "kg_lost": None}
    if not text:
        return info

    # Look for patterns with percentage: "3% weight loss over 2 months"
    pct_patterns = [
        r'(?:~|about|approximately\s+)?(\d+(?:\.\d+)?)\s*%\s*(?:unintentional\s+)?weight\s*loss\s*(?:over|in|within|during)\s*(\d+)\s*months?',
        r'weight\s*loss\s*(?:of|~)?\s*(\d+(?:\.\d+)?)\s*%\s*(?:over|in|within|during)\s*(\d+)\s*months?',
        # Pattern where timeframe precedes percentage: "over 3 months, ~5.4% unintentional loss"
        r'(?:over|in|within|during)\s*(\d+)\s*months?\s*,?\s*(?:~|about|approximately\s+)?(\d+(?:\.\d+)?)\s*%\s*(?:unintentional\s+)?(?:weight\s+)?loss',
        r'(\d+(?:\.\d+)?)\s*%\s*(?:unintentional\s+)?(?:weight\s+)?loss',
    ]

    # Pattern index 2 has reversed group order (months first, then percentage)
    for idx, pattern in enumerate(pct_patterns):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            if idx == 2:
                # timeframe-before-percentage pattern: group(1)=months, group(2)=percentage
                info["timeframe_months"] = int(match.group(1))
                info["percent_lost"] = float(match.group(2))
            else:
                info["percent_lost"] = float(match.group(1))
                if match.lastindex >= 2:
                    info["timeframe_months"] = int(match.group(2))
            return info

    # Look for patterns with kg: "4 kg weight loss over 3 months"
    kg_patterns = [
        r'(?:unintentional\s+)?~?\s*(\d+(?:\.\d+)?)\s*kg\s*\([^)]*\)\s*(?:weight\s+)?loss\s*(?:over|in|within|during)\s*(?:the\s+last\s+)?(\d+)\s*months?',
        r'(\d+(?:\.\d+)?)\s*kg\s*(?:unintentional\s+)?(?:weight\s+)?loss\s*(?:over|in|within|during)\s*(?:the\s+last\s+)?(\d+)\s*months?',
        r'weight\s*loss\s*(?:of|~)?\s*\(?\s*~?\s*(\d+(?:\.\d+)?)\s*kg\s*\)?\s*(?:over|in|within|during)\s*(?:the\s+last\s+)?(\d+)\s*months?',
        r'(?:recent|recent\s+unintentional)?\s*weight\s*loss\s*\(\s*~?\s*(\d+(?:\.\d+)?)\s*kg\s*\)',
        r'weight\s*loss\s*\(\s*~?\s*(\d+(?:\.\d+)?)\s*kg\s*\)',
        r'(\d+(?:\.\d+)?)\s*kg\s*(?:unintentional\s+)?(?:weight\s+)?loss',
        r'weight\s*loss\s*(?:of|~)?\s*(\d+(?:\.\d+)?)\s*kg',
        r'(\d+(?:\.\d+)?)\s*kg\s*(?:over|in|within|during)\s*(?:the\s+)?(?:last\s+)?(\d+)\s*months?',
    ]

    for pattern in kg_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            kg_lost = float(match.group(1))
            info["kg_lost"] = kg_lost
            if match.lastindex >= 2:
                info["timeframe_months"] = int(match.group(2))
            # If no timeframe found, check for 'recent' keyword as ~3 months
            if info["timeframe_months"] is None and re.search(r'recent', text, re.IGNORECASE):
                info["timeframe_months"] = 3
            # Convert kg to percentage if current weight is available
            if current_weight_kg and current_weight_kg > 0:
                pre_illness_weight = current_weight_kg + kg_lost
                info["percent_lost"] = round((kg_lost / pre_illness_weight) * 100, 1)
            return info

    return info


def assess_nutritional_status(bmi: float = None, weight_loss_pct: float = None,
                               weight_loss_months: int = None,
                               food_intake_pct: float = None,
                               kg_lost: float = None) -> tuple:
    """
    Assess nutritional status score (0-3) per NRS-2002 criteria.

    Returns (score, reasoning)
    """
    score = 0
    reasons = []

    # Score 3 criteria (most severe)
    if bmi is not None and bmi < 18.5 and bmi > 0:
        score = 3
        reasons.append(f"BMI {bmi:.1f} < 18.5 with impaired general condition")
        return score, "; ".join(reasons)

    if food_intake_pct is not None and food_intake_pct <= 25:
        score = 3
        reasons.append(f"Food intake ~{food_intake_pct}% of requirement (0-25% range)")
        # Don't return yet, check weight loss too

    if weight_loss_pct is not None:
        if weight_loss_months is not None:
            # Weight loss >5% in 1 month -> score 3
            if weight_loss_pct > 5 and weight_loss_months <= 1:
                score = max(score, 3)
                reasons.append(f"Weight loss {weight_loss_pct}% in {weight_loss_months} month(s) (>5% in 1 month)")
            # Weight loss >15% in 3 months -> score 3
            elif weight_loss_pct > 15 and weight_loss_months <= 3:
                score = max(score, 3)
                reasons.append(f"Weight loss {weight_loss_pct}% in {weight_loss_months} month(s) (>15% in 3 months)")
            # Weight loss >5% in 2 months -> score 2
            elif weight_loss_pct > 5 and weight_loss_months <= 2:
                score = max(score, 2)
                reasons.append(f"Weight loss {weight_loss_pct}% in {weight_loss_months} month(s) (>5% in 2 months)")
            # Weight loss >5% in 3 months -> score 1
            elif weight_loss_pct > 5 and weight_loss_months <= 3:
                score = max(score, 1)
                reasons.append(f"Weight loss {weight_loss_pct}% in {weight_loss_months} month(s) (>5% in 3 months)")
            else:
                reasons.append(f"Weight loss {weight_loss_pct}% in {weight_loss_months} month(s) (not exceeding threshold for higher score)")
        else:
            # Unknown timeframe - use percentage alone
            if weight_loss_pct > 15:
                score = max(score, 3)
                reasons.append(f"Weight loss {weight_loss_pct}% (severe, timeframe unknown)")
            elif weight_loss_pct > 5:
                score = max(score, 1)
                reasons.append(f"Weight loss {weight_loss_pct}% (timeframe unknown, assigning minimum score 1)")

    # Handle kg_lost directly when percentage is not available
    # Use conservative estimates: for a typical adult, 1kg ≈ 1.5-2% body weight
    # NRS-2002 thresholds: >5% in 3mo=1, >5% in 2mo=2, >5% in 1mo=3
    if weight_loss_pct is None and kg_lost is not None and kg_lost > 0:
        # Estimate percentage assuming typical elderly weight range (50-70kg)
        # Use 60kg as a reasonable reference for percentage estimation
        estimated_ref_weight = 60.0
        estimated_pct = round((kg_lost / (estimated_ref_weight + kg_lost)) * 100, 1)
        if weight_loss_months is not None:
            if estimated_pct > 5 and weight_loss_months <= 1:
                score = max(score, 3)
                reasons.append(f"Weight loss ~{kg_lost}kg (est. {estimated_pct}%) in {weight_loss_months} month(s) (>5% in 1 month)")
            elif estimated_pct > 5 and weight_loss_months <= 2:
                score = max(score, 2)
                reasons.append(f"Weight loss ~{kg_lost}kg (est. {estimated_pct}%) in {weight_loss_months} month(s) (>5% in 2 months)")
            elif estimated_pct > 5 and weight_loss_months <= 3:
                score = max(score, 1)
                reasons.append(f"Weight loss ~{kg_lost}kg (est. {estimated_pct}%) in {weight_loss_months} month(s) (>5% in 3 months)")
            else:
                reasons.append(f"Weight loss ~{kg_lost}kg (est. {estimated_pct}%) in {weight_loss_months} month(s)")
        else:
            if estimated_pct > 5:
                score = max(score, 1)
                reasons.append(f"Weight loss ~{kg_lost}kg (est. {estimated_pct}%, timeframe unknown, assigning minimum score 1)")
            else:
                reasons.append(f"Weight loss ~{kg_lost}kg (est. {estimated_pct}%, below threshold)")

    # Score 2 criteria (BMI-related)
    if bmi is not None and 18.5 <= bmi <= 20.5:
        score = max(score, 2)
        reasons.append(f"BMI {bmi:.1f} in 18.5-20.5 range with impaired general condition")

    # Score 2 criteria (food intake)
    if food_intake_pct is not None and 25 < food_intake_pct <= 50:
        score = max(score, 2)
        reasons.append(f"Food intake ~{food_intake_pct}% of requirement (25-50% range)")

    # Score 1 criteria (food intake) - NRS-2002: 50-75% of normal requirement
    # Note: 50% boundary belongs to the 25-50% range (score 2) to avoid overlap
    if food_intake_pct is not None and 50 < food_intake_pct <= 75:
        score = max(score, 1)
        reasons.append(f"Food intake ~{food_intake_pct}% of requirement (50-75% range)")

    # Score 1 criteria (weight loss >5% in 3 months)
    if weight_loss_pct is not None and weight_loss_pct > 5:
        if weight_loss_months is not None and weight_loss_months <= 3 and weight_loss_months > 2:
            score = max(score, 1)

    if score == 0:
        reasons.append("No significant nutritional impairment identified")

    return score, "; ".join(reasons)


def assess_disease_severity(diagnoses: list, current_ward: str = "",
                             on_mechanical_ventilation: bool = False) -> tuple:
    """
    Assess disease severity score (0-3) per NRS-2002 criteria.

    Score 3 (Severe): ICU patients with APACHE >10, mechanical ventilation,
                       head injury, bone marrow transplantation
    Score 2 (Moderate): Major abdominal surgery, stroke, severe pneumonia,
                        hematologic malignancy
    Score 1 (Mild): Hip fracture, chronic disease with acute complications,
                    cirrhosis, COPD, hemodialysis, diabetes, oncology
    Score 0: Normal nutritional requirements

    Returns (score, reasoning)
    """
    current_ward = current_ward or ""
    score = 0
    reasons = []

    # Check for ICU admission with mechanical ventilation -> Score 3
    icu_keywords = ["icu", "intensive care"]
    mv_keywords = ["mechanical ventilation", "ventilat", "intubat", "respiratory failure"]

    is_icu = any(kw in (current_ward or "").lower() for kw in icu_keywords)

    all_diagnosis_text = " ".join(d.get("diagnosis_name", "").lower() for d in diagnoses)

    has_mv = on_mechanical_ventilation or any(kw in all_diagnosis_text for kw in mv_keywords)

    # Score 3: Severe stress
    if is_icu and has_mv:
        score = 3
        reasons.append("ICU patient on mechanical ventilation (severe stress)")
        return score, "; ".join(reasons)

    severe_keywords = ["mechanical ventilation", "intensive care", "apache",
                       "head injury", "brain injury", "traumatic brain",
                       "bone marrow transplant", "stem cell transplant"]

    for d in diagnoses:
        diag_lower = d.get("diagnosis_name", "").lower()
        matched = False
        for kw in severe_keywords:
            if kw in diag_lower:
                score = max(score, 3)
                if not matched:
                    reasons.append(f"Diagnosis '{d.get('diagnosis_name')}' indicates severe stress")
                    matched = True

    if score >= 3:
        return score, "; ".join(reasons) if reasons else "Severe stress condition identified"

    # Score 2: Moderate stress
    moderate_keywords = ["major abdominal surgery", "abdominal surgery", "laparotomy",
                        "bowel obstruction", "intestinal obstruction",
                        "stroke", "cerebrovascular accident",
                        "severe pneumonia", "pneumonia", "hematologic malignancy",
                        "leukemia", "lymphoma", "major surgery",
                        "severe infection", "sepsis", "septic",
                        "acute febrile illness", "acute febrile",
                        "postoperative", "post-op", "post op",
                        "hypoxemia", "respiratory failure",
                        "acute surgical", "surgical complication"]

    if is_icu and not has_mv:
        score = max(score, 2)
        reasons.append("ICU patient without mechanical ventilation (moderate stress)")

    for d in diagnoses:
        diag_lower = d.get("diagnosis_name", "").lower()
        matched = False
        for kw in moderate_keywords:
            if kw in diag_lower:
                if score < 2:
                    score = 2
                if not matched:
                    reasons.append(f"Diagnosis '{d.get('diagnosis_name')}' indicates moderate stress")
                    matched = True

    if score >= 2:
        return score, "; ".join(reasons) if reasons else "Moderate stress condition identified"

    # Score 1: Mild stress
    mild_keywords = ["hip fracture", "femur fracture", "proximal femur",
                    "cirrhosis", "copd", "chronic obstructive pulmonary",
                    "hemodialysis", "dialysis", "diabetes", "oncology", "cancer",
                    "malignant", "neoplasm", "tumor", "tumour", "carcinoma",
                    "hypertension", "chronic disease",
                    "delirium", "confusional state", "acute confusional",
                    "acute medical illness", "acute illness",
                    "infection", "sepsis", "urinary tract infection", "uti",
                    "pneumonia", "fever", "cellulitis", "cholangitis",
                    "pancreatitis", "acute kidney"]

    for d in diagnoses:
        diag_lower = d.get("diagnosis_name", "").lower()
        matched = False
        for kw in mild_keywords:
            if kw in diag_lower:
                if score < 1:
                    score = 1
                if not matched:
                    reasons.append(f"Diagnosis '{d.get('diagnosis_name')}' indicates mild stress")
                    matched = True

    if score == 0:
        reasons.append("No significant stress metabolism identified")

    return score, "; ".join(reasons)


def assess_food_intake(present_illness: str, clinical_text: str = "") -> tuple:
    """
    Estimate food intake as percentage of normal requirement from clinical text.

    NRS-2002 food intake categories:
    - 0-25% of requirement → score 3
    - 25-50% of requirement → score 2
    - 50-75% of requirement → score 1
    - >75% of requirement → score 0

    Returns (estimated_pct, reasoning)
    """
    combined_text = (present_illness or "") + " " + (clinical_text or "")
    combined_lower = combined_text.lower()

    # Try to extract explicit percentage-based intake descriptions first
    # Patterns like "50-75% of usual", "intake 50-75% of normal"
    pct_intake_patterns = [
        r'(?:intake|oral intake|food intake|nutrition intake)\s*(?:is\s*)?(?:reduced\s*)?(?:\(\s*)?(?:~|about|approximately\s+)?(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*%\s*\)?\s*(?:of|/)?\s*(?:usual|normal|requirement|baseline)',
        r'(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*%\s*(?:of|/)?\s*(?:usual|normal|requirement|baseline)\s*(?:intake|requirement|diet)',
        r'(?:intake|oral intake|food intake|nutrition intake)\s*(?:is\s*)?(?:reduced\s*)?(?:\(\s*)?(?:~|about|approximately\s+)?(\d+(?:\.\d+)?)\s*%\s*\)?\s*(?:of|/)?\s*(?:usual|normal|requirement)',
        r'(?:approximately|about|~)\s*(\d+(?:\.\d+)?)\s*%\s*(?:of|/)\s*(?:usual|normal|regular|baseline)\s*(?:oral\s+)?(?:intake|diet|requirement|consumption)',
        r'(\d+(?:\.\d+)?)\s*%\s*(?:of|/)\s*(?:usual|normal|regular|baseline)\s*(?:intake|diet|requirement|consumption)',
        r'(?:intake|oral intake|food intake|nutrition intake)\s*(?:is\s*)?reduced\s*\(\s*~\s*(\d+(?:\.\d+)?)\s*%\s*(?:of|/)\s*(?:usual|normal|regular|baseline|requirement)?\s*\)',
    ]

    for pattern in pct_intake_patterns:
        match = re.search(pattern, combined_lower)
        if match:
            low = float(match.group(1))
            high = float(match.group(2)) if match.lastindex >= 2 else low
            # Use the midpoint of the range as the estimate
            midpoint = (low + high) / 2
            return midpoint, f"Food intake approximately {low:.0f}-{high:.0f}% of usual (estimated midpoint: {midpoint:.0f}%)"

    # NPO with no intake at all
    if "npo" in combined_lower and ("no intake" in combined_lower or "nothing" in combined_lower):
        return 0, "NPO with no food intake"

    # NPO since intubation (recent, but may have had intake before)
    if "npo" in combined_lower and "intubat" in combined_lower:
        return 25, "NPO since intubation; minimal to no oral intake in hospital"

    # Reduced intake (also matches 'reduced oral intake', 'decreased oral intake', etc.)
    reduced_intake_pattern = r'(?:reduced|decreased|diminished|poor|limited)\s+(?:oral\s+)?intake'
    if re.search(reduced_intake_pattern, combined_lower):
        if "severe" in combined_lower or "minimal" in combined_lower:
            return 25, "Severely reduced food intake reported"
        return 50, "Reduced food intake reported"

    # NPO alone
    if "npo" in combined_lower:
        return 25, "NPO status; minimal to no oral intake"

    # Patterns like "intake <50%", "intake <25%", "intake <75%"
    lt_intake_match = re.search(
        r'intake\s*<\s*(\d+(?:\.\d+)?)\s*%', combined_lower
    )
    if lt_intake_match:
        upper = float(lt_intake_match.group(1))
        estimate = upper * 0.75  # estimate ~75% of the upper bound
        return round(estimate), f"Intake <{upper:.0f}% of requirement (estimated ~{estimate:.0f}%)"

    # Patterns like "intake >X%" or descriptions of reduced intake with percentage
    gt_intake_match = re.search(
        r'intake\s*>\s*(\d+(?:\.\d+)?)\s*%', combined_lower
    )
    if gt_intake_match:
        lower = float(gt_intake_match.group(1))
        estimate = min(lower * 1.2, 100)
        return round(estimate), f"Intake >{lower:.0f}% of requirement (estimated ~{estimate:.0f}%)"

    # Normal intake
    return 75, "Appears to have adequate intake"


async def calculate_nrs2002(patient_id: str) -> dict:
    """
    Calculate NRS-2002 score for a given patient.

    Returns a dict with all component scores and total.
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Get patient demographics
        demo_rows = await query_sql(manager, f"""
            SELECT pi.patient_id, pi.gender, pi.birth_date,
                   vi.patient_age, vi.patient_age_unit,
                   vi.admission_time, vi.admission_dept_name,
                   vi.admission_ward_name, vi.current_ward_name,
                   vi.major_diagnosis
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 5
        """)

        if not demo_rows:
            return {"error": f"No patient data found for {patient_id}"}

        demo = demo_rows[0]
        age = safe_int(demo.get("patient_age"))
        current_ward = demo.get("current_ward_name", "")

        # 2. Get height and weight from vital signs
        vitals_rows = await query_sql(manager, f"""
            SELECT patient_id, height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND height IS NOT NULL AND height != ''
              AND weight IS NOT NULL AND weight != ''
            ORDER BY measure_time DESC LIMIT 5
        """)

        height_cm = None
        weight_kg = None
        bmi = None

        if vitals_rows:
            height_cm = safe_float(vitals_rows[0].get("height"))
            weight_kg = safe_float(vitals_rows[0].get("weight"))
            if height_cm and weight_kg and height_cm > 0:
                bmi = calculate_bmi(weight_kg, height_cm)

        # 2b. Try to get height/weight from vital signs with any available data
        if not weight_kg or not height_cm:
            any_vitals = await query_sql(manager, f"""
                SELECT patient_id, height, weight, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                  AND (weight IS NOT NULL AND weight != '' OR height IS NOT NULL AND height != '')
                ORDER BY measure_time DESC LIMIT 10
            """)
            for v in any_vitals:
                w = safe_float(v.get("weight"))
                h = safe_float(v.get("height"))
                if w and w > 0 and not weight_kg:
                    weight_kg = w
                if h and h > 0 and not height_cm:
                    height_cm = h
            if height_cm and weight_kg and height_cm > 0 and not bmi:
                bmi = calculate_bmi(weight_kg, height_cm)

        # 3. Get admission record for nutritional history
        admit_rows = await query_sql(manager, f"""
            SELECT patient_id, chief_complaints, present_illness, past_medical_history,
                   physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY create_time DESC LIMIT 3
        """)

        present_illness = ""
        past_medical_history = ""
        admission_diagnosis = ""
        physical_exam = ""

        if admit_rows:
            present_illness = admit_rows[0].get("present_illness", "") or ""
            past_medical_history = admit_rows[0].get("past_medical_history", "") or ""
            admission_diagnosis = admit_rows[0].get("admission_diagnosis", "") or ""
            physical_exam = admit_rows[0].get("physical_examination", "") or ""

        # 4. Get diagnostic records
        diag_rows = await query_sql(manager, f"""
            SELECT patient_id, diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC LIMIT 15
        """)

        # 4b. Get examination reports for nutritional data (weight loss, food intake, BMI)
        exam_rows = await query_sql(manager, f"""
            SELECT exam_item_name, exam_findings, exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_item_name ILIKE '%nutrition%' OR exam_findings ILIKE '%weight loss%'
                   OR exam_findings ILIKE '%intake%' OR exam_findings ILIKE '%food%'
                   OR exam_item_name ILIKE '%diet%' OR exam_findings ILIKE '%bmi%'
                   OR exam_findings ILIKE '%body mass index%' OR exam_findings ILIKE '%height%'
                   OR exam_findings ILIKE '%weight%')
            ORDER BY report_time DESC LIMIT 10
        """)

        exam_text = " ".join([
            (r.get("exam_findings", "") or "") + " " + (r.get("medical_history", "") or "") + " " + (r.get("exam_conclusion", "") or "")
            for r in exam_rows
        ])

        # 4c. Also get ALL examination reports to search for BMI/height/weight
        all_exam_rows = await query_sql(manager, f"""
            SELECT exam_findings, exam_conclusion, medical_history, summary_note, comment
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 20
        """)

        all_exam_text = " ".join([
            (r.get("exam_findings", "") or "") + " " + (r.get("exam_conclusion", "") or "") + " "
            + (r.get("medical_history", "") or "") + " " + (r.get("summary_note", "") or "") + " "
            + (r.get("comment", "") or "")
            for r in all_exam_rows
        ])

        # 5. Extract weight loss info from clinical text (include exam reports)
        clinical_text = " ".join([
            admit_rows[0].get("chief_complaints", "") or "" if admit_rows else "",
            present_illness, past_medical_history, admission_diagnosis,
            physical_exam,
            " ".join(d.get("diagnosis_name", "") for d in diag_rows),
            exam_text,
            all_exam_text
        ])

        # 5b. Try to extract BMI from clinical text if not available
        if not bmi:
            bmi_match = re.search(r'(?:(?:BMI|body mass index)\s*(?:is|of|=|:|~)?\s*(?:~|approximately|about)?\s*)(\d+\.?\d*)', clinical_text, re.IGNORECASE)
            if bmi_match:
                bmi = float(bmi_match.group(1))

        # 5c. Try to extract height/weight from clinical text if not available
        if not height_cm:
            ht_match = re.search(r'(?:height|ht)\s*(?:is|of|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:cm|centimeter)', clinical_text, re.IGNORECASE)
            if ht_match:
                height_cm = float(ht_match.group(1))
            else:
                ht_match2 = re.search(r'(\d+(?:\.\d+)?)\s*(?:cm|centimeter)\s*(?:tall|height)', clinical_text, re.IGNORECASE)
                if ht_match2:
                    height_cm = float(ht_match2.group(1))

        if not weight_kg:
            wt_match = re.search(r'(?:weight|wt)\s*(?:is|of|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:kg|kilogram)', clinical_text, re.IGNORECASE)
            if wt_match:
                weight_kg = float(wt_match.group(1))

        # Recalculate BMI if we now have both height and weight
        if not bmi and height_cm and weight_kg and height_cm > 0:
            bmi = calculate_bmi(weight_kg, height_cm)

        weight_loss_info = extract_weight_loss_info(clinical_text, current_weight_kg=weight_kg)
        weight_loss_pct = weight_loss_info.get("percent_lost")
        weight_loss_months = weight_loss_info.get("timeframe_months")
        weight_loss_kg = weight_loss_info.get("kg_lost")

        # If we have kg_lost but no percentage (because current weight unknown),
        # try to estimate percentage using available data
        if weight_loss_kg and not weight_loss_pct:
            # If BMI is known, estimate weight from BMI (assume height ~165cm for elderly)
            if bmi and bmi > 0:
                est_height_m = (height_cm / 100.0) if height_cm else 1.65
                est_current_weight = bmi * (est_height_m ** 2)
                est_pre_illness_weight = est_current_weight + weight_loss_kg
                weight_loss_pct = round((weight_loss_kg / est_pre_illness_weight) * 100, 1)
                weight_loss_months = weight_loss_months or 3
            elif weight_loss_kg >= 5:
                weight_loss_pct = 5.1  # just over 5% threshold
                weight_loss_months = weight_loss_months or 3
            elif weight_loss_kg >= 3:
                # For elderly patients, use typical weight ~60kg as reference
                # 3kg / (60+3) ≈ 4.8%, 4kg / (60+4) ≈ 6.3%
                est_ref_weight = 60.0
                weight_loss_pct = round((weight_loss_kg / (est_ref_weight + weight_loss_kg)) * 100, 1)
                weight_loss_months = weight_loss_months or 3
            else:
                weight_loss_pct = weight_loss_kg  # use kg as rough % proxy
                weight_loss_months = weight_loss_months or 3

        # 6. Estimate food intake
        food_intake_pct, food_intake_reason = assess_food_intake(present_illness, clinical_text)

        # 7. Assess nutritional status score
        ns_score, ns_reason = assess_nutritional_status(
            bmi=bmi,
            weight_loss_pct=weight_loss_pct,
            weight_loss_months=weight_loss_months,
            food_intake_pct=food_intake_pct,
            kg_lost=weight_loss_kg
        )

        # 8. Assess disease severity score
        ds_score, ds_reason = assess_disease_severity(
            diagnoses=diag_rows,
            current_ward=current_ward
        )

        # 9. Age adjustment
        age_adj = 1 if (age is not None and age >= 70) else 0
        age_reason = f"Age {age} >= 70: add 1 point" if age_adj else f"Age {age} < 70: no adjustment"

        # 10. Calculate total score
        total_score = ns_score + ds_score + age_adj
        at_risk = total_score >= 3

        result = {
            "patient_id": patient_id,
            "age": age,
            "bmi": round(bmi, 1) if bmi else None,
            "height_cm": height_cm,
            "weight_kg": weight_kg,
            "weight_loss_pct": weight_loss_pct,
            "weight_loss_months": weight_loss_months,
            "food_intake_estimate_pct": food_intake_pct,
            "food_intake_reason": food_intake_reason,
            "nutritional_status_score": ns_score,
            "nutritional_status_reason": ns_reason,
            "disease_severity_score": ds_score,
            "disease_severity_reason": ds_reason,
            "age_adjustment": age_adj,
            "age_adjustment_reason": age_reason,
            "total_score": total_score,
            "at_nutritional_risk": at_risk,
            "interpretation": (
                "Patient is AT NUTRITIONAL RISK (score >= 3). "
                "A nutritional care plan should be initiated."
                if at_risk
                else "Patient is NOT at nutritional risk (score < 3). "
                "Routine screening should be repeated weekly."
            )
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate NRS-2002 (Nutrition Risk Screening 2002) score for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_nrs2002(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()