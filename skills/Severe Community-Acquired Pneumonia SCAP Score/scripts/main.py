#!/usr/bin/env python3
"""
Severe Community-Acquired Pneumonia (SCAP) Score Calculator

Predicts risk of adverse outcomes (mortality, need for mechanical ventilation,
septic shock) in ED patients with community-acquired pneumonia.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(raw):
    """Parse MCP SQL result, extracting the actual data rows."""
    if raw is None:
        return []
    if isinstance(raw, str):
        data = json.loads(raw)
    elif isinstance(raw, list):
        data = raw
    else:
        return []
    # MCP wraps results in [{'sql_id': 0, 'result': [...rows...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'result' in first:
            return first['result']
    return data


def safe_float(val):
    """Safely convert a value to float, returning None on failure.
    Handles strings like '36 /min', '110 /min', '98', etc."""
    if val is None:
        return None
    try:
        if isinstance(val, str):
            import re
            match = re.search(r'([0-9]+\.?[0-9]*)', val)
            if match:
                return float(match.group(1))
            return None
        return float(val)
    except (ValueError, TypeError):
        return None


def safe_int(val):
    """Safely convert a value to int, returning None on failure."""
    if val is None:
        return None
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return None


def calculate_scap_score(ph, systolic_pressure, resp_rate, bun,
                         altered_mental_status, paO2, fio2_percent,
                         age, multilobar):
    """
    Calculate the SCAP Score based on clinical parameters.
    """
    score = 0
    details = []

    # Arterial pH < 7.30 → +13
    if ph is not None and ph < 7.30:
        score += 13
        details.append({"criterion": "Arterial pH < 7.30", "value": ph, "points": 13})
    else:
        details.append({"criterion": "Arterial pH < 7.30", "value": ph, "points": 0})

    # Systolic pressure < 90 mmHg → +11
    if systolic_pressure is not None and systolic_pressure < 90:
        score += 11
        details.append({"criterion": "Systolic BP < 90 mmHg", "value": systolic_pressure, "points": 11})
    else:
        details.append({"criterion": "Systolic BP < 90 mmHg", "value": systolic_pressure, "points": 0})

    # Respiratory rate > 30 breaths/min → +9
    if resp_rate is not None and resp_rate > 30:
        score += 9
        details.append({"criterion": "Respiratory rate > 30/min", "value": resp_rate, "points": 9})
    else:
        details.append({"criterion": "Respiratory rate > 30/min", "value": resp_rate, "points": 0})

    # BUN > 30 mg/dL → +5
    if bun is not None and bun > 30:
        score += 5
        details.append({"criterion": "BUN > 30 mg/dL", "value": bun, "points": 5})
    else:
        details.append({"criterion": "BUN > 30 mg/dL", "value": bun, "points": 0})

    # Altered mental status → +5
    if altered_mental_status:
        score += 5
        details.append({"criterion": "Altered mental status", "value": True, "points": 5})
    else:
        details.append({"criterion": "Altered mental status", "value": False, "points": 0})

    # PaO2 < 54 mmHg or PaO2/FiO2 < 250 → +6
    pao2_points = 0
    pao2_fio2_ratio = None
    # Normalize FiO2: if stored as decimal (e.g., 0.60), keep as fraction; if percentage (e.g., 60), convert
    fio2_fraction = None
    if fio2_percent is not None:
        if fio2_percent <= 1.0:
            fio2_fraction = fio2_percent  # already a fraction (e.g., 0.60)
        else:
            fio2_fraction = fio2_percent / 100.0  # convert percentage to fraction
    if paO2 is not None:
        if paO2 < 54:
            pao2_points = 6
        elif fio2_fraction is not None and fio2_fraction > 0:
            pao2_fio2_ratio = paO2 / fio2_fraction
            if pao2_fio2_ratio < 250:
                pao2_points = 6
    score += pao2_points
    if pao2_fio2_ratio is not None:
        val_str = f"PaO2={paO2}, FiO2={fio2_percent}, PaO2/FiO2={pao2_fio2_ratio:.1f}"
    else:
        val_str = f"PaO2={paO2}, FiO2={fio2_percent}"
    details.append({
        "criterion": "PaO2 < 54 mmHg or PaO2/FiO2 < 250",
        "value": val_str,
        "points": pao2_points
    })

    # Age ≥ 80 years → +5
    if age is not None and age >= 80:
        score += 5
        details.append({"criterion": "Age ≥ 80 years", "value": age, "points": 5})
    else:
        details.append({"criterion": "Age ≥ 80 years", "value": age, "points": 0})

    # Multilobar/bilateral infiltrates → +5
    if multilobar:
        score += 5
        details.append({"criterion": "Multilobar/bilateral infiltrates", "value": True, "points": 5})
    else:
        details.append({"criterion": "Multilobar/bilateral infiltrates", "value": False, "points": 0})

    # Risk stratification
    if score >= 10:
        risk_category = "High risk - ICU admission strongly recommended"
    elif score >= 3:
        risk_category = "Moderate risk - Consider ICU admission; close monitoring required"
    else:
        risk_category = "Low risk - Floor admission may be appropriate"

    return {
        "scap_score": score,
        "risk_category": risk_category,
        "details": details
    }


def _is_negated(text, keyword):
    """Check if a keyword is negated in the text (e.g., 'no confusion', 'without delirium')."""
    import re
    # Look for negation words within ~4 words before the keyword
    negation_words = ["no ", "not ", "without ", "absent ", "denies ", "denied ",
                      "negative for ", "no evidence of ", "no signs of "]
    # Find the position of the keyword in the text
    idx = text.find(keyword)
    if idx == -1:
        return False
    # Check the text preceding the keyword (up to 25 chars before)
    preceding = text[max(0, idx - 25):idx]
    for neg in negation_words:
        if neg in preceding:
            return True
    return False


def check_altered_mental_status(diagnoses, physical_exam=None):
    """Check for altered mental status from diagnostic records and physical exam."""
    keywords = ["altered mental status", "confusion", "confused", "encephalopathy", "delirium",
                "altered sensorium", "obtunded", "lethargic", "somnolent"]
    for d in diagnoses:
        diag_name = (d.get("diagnosis_name") or "").lower()
        for kw in keywords:
            if kw in diag_name and not _is_negated(diag_name, kw):
                return True
    # Also check physical examination text
    if physical_exam:
        exam_lower = physical_exam.lower()
        for kw in keywords:
            if kw in exam_lower and not _is_negated(exam_lower, kw):
                return True
    return False


def check_multilobar(exams):
    """Check for multilobar or bilateral infiltrates from examination reports."""
    keywords = ["multilobar", "bilateral", "both lungs"]
    for e in exams:
        findings = (e.get("exam_findings") or "").lower()
        conclusion = (e.get("exam_conclusion") or "").lower()
        summary = (e.get("summary_note") or "").lower()
        intact = (e.get("intact_exam_report") or "").lower()
        combined_text = f"{findings} {conclusion} {summary} {intact}"
        for kw in keywords:
            if kw in combined_text and not _is_negated(combined_text, kw):
                return True
    return False


async def main():
    parser = argparse.ArgumentParser(description="SCAP Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # --- Query patient demographics for age ---
    age_sql = f"""
    SELECT patient_id, birth_date
    FROM patient_information
    WHERE patient_id = '{patient_id}' AND is_valid = true
    """
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": age_sql}
    )
    age_rows = parse_mcp_result(age_result)
    age = None
    if age_rows:
        birth_date = age_rows[0].get("birth_date")
        if birth_date:
            try:
                bd = datetime.strptime(str(birth_date)[:10], "%Y-%m-%d")
                age = (datetime.now() - bd).days // 365
            except ValueError:
                age = None

    # --- Query visit_inpatient for age if not found ---
    if age is None:
        visit_age_sql = f"""
        SELECT patient_age, patient_age_unit
        FROM visit_inpatient
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY admission_time DESC
        LIMIT 1
        """
        visit_age_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": visit_age_sql}
        )
        visit_age_rows = parse_mcp_result(visit_age_result)
        if visit_age_rows:
            raw_age = safe_int(visit_age_rows[0].get("patient_age"))
            age_unit = (visit_age_rows[0].get("patient_age_unit") or "").lower()
            if raw_age is not None:
                if "year" in age_unit or age_unit == "":
                    age = raw_age
                elif "month" in age_unit:
                    age = 0

    # --- Query vital signs (all recent, to find pre-intubation values) ---
    vitals_sql = f"""
    SELECT patient_id, breathe, systolic_pressure, temperature, heart_rate, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC
    """
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_sql}
    )
    vitals_rows = parse_mcp_result(vitals_result)
    resp_rate = None
    systolic_pressure = None
    for vrow in (vitals_rows or []):
        rr_candidate = safe_float(vrow.get("breathe"))
        sbp_candidate = safe_float(vrow.get("systolic_pressure"))
        # Take the first (most recent) row where we can extract numeric values
        if resp_rate is None and rr_candidate is not None:
            resp_rate = rr_candidate
        if systolic_pressure is None and sbp_candidate is not None:
            systolic_pressure = sbp_candidate
        if resp_rate is not None and systolic_pressure is not None:
            break

    # --- Query laboratory results (ABG and BMP) ---
    labs_sql = f"""
    SELECT test_item_name, test_result, sample_name, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
        AND (test_item_name ILIKE '%pH%'
             OR test_item_name ILIKE '%PaO2%'
             OR test_item_name ILIKE '%FiO2%'
             OR test_item_name ILIKE '%BUN%'
             OR test_item_name ILIKE '%urea%')
    ORDER BY report_time DESC
    """
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": labs_sql}
    )
    labs_rows = parse_mcp_result(labs_result)

    ph = None
    paO2 = None
    fio2_percent = None
    bun = None

    # Pair PaO2 and FiO2 from the same ABG (closest report_time)
    # Take most recent values for each criterion
    for lab in (labs_rows or []):
        item = (lab.get("test_item_name") or "").strip().lower()
        val = safe_float(lab.get("test_result"))
        if "ph" in item and "pao2" not in item and "fio2" not in item and ph is None and val is not None:
            ph = val
        elif "pao2" in item and paO2 is None and val is not None:
            paO2 = val
        elif "fio2" in item and fio2_percent is None and val is not None:
            fio2_percent = val
        elif "bun" in item and "pao2" not in item and "fio2" not in item and bun is None and val is not None:
            bun = val

    # If FiO2 not found in lab results, search admission_record text
    if fio2_percent is None:
        import re as _re
        admit_fio2_sql = f"""
        SELECT physical_examination, chief_complaints, present_illness, document_content
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY admission_time DESC
        LIMIT 1
        """
        admit_fio2_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": admit_fio2_sql}
        )
        admit_fio2_rows = parse_mcp_result(admit_fio2_result)
        if admit_fio2_rows:
            for row in admit_fio2_rows:
                for field in ["physical_examination", "chief_complaints", "present_illness", "document_content"]:
                    text = row.get(field) or ""
                    # Match patterns like "FiO2 0.90", "FiO2 90%", "FiO2 90", "FIO2 0.9"
                    match = _re.search(r'FiO2\s+(\d+\.?\d*)', text, _re.IGNORECASE)
                    if match:
                        fio2_val = safe_float(match.group(1))
                        if fio2_val is not None:
                            fio2_percent = fio2_val
                            break
                if fio2_percent is not None:
                    break

    # --- If FiO2 not found in labs, try to extract from admission_record text ---
    if fio2_percent is None:
        admit_fio2_sql = f"""
        SELECT physical_examination, chief_complaints, present_illness, document_content
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY admission_time DESC
        LIMIT 1
        """
        admit_fio2_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": admit_fio2_sql}
        )
        admit_fio2_rows = parse_mcp_result(admit_fio2_result)
        if admit_fio2_rows:
            import re as _re
            for row in admit_fio2_rows:
                for field in ["physical_examination", "chief_complaints", "present_illness", "document_content"]:
                    text = row.get(field) or ""
                    # Match patterns like "FiO2 0.90", "FiO2=0.9", "FIO2 90%", "FiO2 90"
                    match = _re.search(r'FiO2[\s:=]+([0-9]+\.?[0-9]*)', text, _re.IGNORECASE)
                    if match:
                        parsed_val = safe_float(match.group(1))
                        if parsed_val is not None:
                            fio2_percent = parsed_val
                            break
                if fio2_percent is not None:
                    break

    # --- Query examination reports for multilobar/bilateral (also used for FiO2 extraction) ---
    exams_sql = f"""
    SELECT exam_type, exam_site, exam_item_name, exam_findings, exam_conclusion,
           summary_note, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC
    """
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exams_sql}
    )
    exams_rows = parse_mcp_result(exams_result)
    multilobar = check_multilobar(exams_rows or [])

    # --- Also try examination_report text for FiO2 ---
    if fio2_percent is None:
        import re as _re2
        for exam_row in (exams_rows or []):
            for field in ["exam_findings", "exam_conclusion", "summary_note", "intact_exam_report"]:
                text = exam_row.get(field) or ""
                match = _re2.search(r'FiO2[\s:=]+([0-9]+\.?[0-9]*)', text, _re2.IGNORECASE)
                if match:
                    parsed_val = safe_float(match.group(1))
                    if parsed_val is not None:
                        fio2_percent = parsed_val
                        break
            if fio2_percent is not None:
                break

    # --- Query diagnostic records for altered mental status ---
    diag_sql = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    """
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_sql}
    )
    diag_rows = parse_mcp_result(diag_result)

    # Also check admission record for altered mental status
    admit_text = ""
    admit_sql = f"""
    SELECT physical_examination, chief_complaints, present_illness, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1
    """
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_sql}
    )
    admit_rows = parse_mcp_result(admit_result)
    if admit_rows:
        row = admit_rows[0]
        parts = [
            row.get("physical_examination") or "",
            row.get("chief_complaints") or "",
            row.get("present_illness") or "",
            row.get("document_content") or ""
        ]
        admit_text = " ".join(parts)

    altered_mental_status = check_altered_mental_status(diag_rows or [], admit_text)

    # --- Calculate SCAP Score ---
    result = calculate_scap_score(
        ph=ph,
        systolic_pressure=systolic_pressure,
        resp_rate=resp_rate,
        bun=bun,
        altered_mental_status=altered_mental_status,
        paO2=paO2,
        fio2_percent=fio2_percent,
        age=age,
        multilobar=multilobar
    )

    print(json.dumps(result, indent=2, ensure_ascii=False))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())