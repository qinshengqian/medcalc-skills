#!/usr/bin/env python3
"""
SMART-COP Score for Pneumonia Severity Calculator

Predicts need for intensive respiratory or vasopressor support (IRVS)
in community-acquired pneumonia (CAP).

Reference: Charles PGP, et al. Clin Infect Dis. 2008;47(3):375-384.

Usage:
    python main.py --patient_id <PATIENT_ID>
    python main.py --patient_id <PATIENT_ID> --confusion
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_sql_result(result):
    """Parse SQL result from MCP executor, handling nested format."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    # Handle format: [{'sql_id': 0, 'result': [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and 'result' in parsed[0]:
            inner = parsed[0]['result']
            # Handle case where result is a string message instead of rows
            if isinstance(inner, str):
                return []
            return inner
        return parsed

    # Handle format: {'result': [...]}
    if isinstance(parsed, dict) and 'result' in parsed:
        inner = parsed['result']
        if isinstance(inner, str):
            return []
        return inner

    return parsed if isinstance(parsed, list) else []


def safe_parse_float(raw_val):
    """Parse a float from a string, handling '<' and '>' prefixes."""
    if not raw_val:
        return None, False
    raw_val = str(raw_val).strip()
    is_below = raw_val.startswith('<') or raw_val.startswith('\u2264')
    numeric_match = re.search(r'[-+]?(?:\d+\.?\d*|\.\d+)', raw_val)
    if not numeric_match:
        return None, is_below
    try:
        val = float(numeric_match.group())
        return val, is_below
    except ValueError:
        return None, is_below


async def get_patient_age(manager, patient_id):
    """Get patient age from examination_report or visit_inpatient."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age FROM examination_report
            WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL
            AND (is_valid IS NULL OR is_valid = true) LIMIT 1;
            """
        },
    )
    rows = parse_sql_result(result)
    if rows and len(rows) > 0 and rows[0].get("patient_age"):
        return int(rows[0]["patient_age"])

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL
            AND (is_valid IS NULL OR is_valid = true)
            ORDER BY admission_time DESC LIMIT 1;
            """
        },
    )
    rows = parse_sql_result(result)
    if rows and len(rows) > 0 and rows[0].get("patient_age"):
        return int(rows[0]["patient_age"])

    return None


async def get_vital_signs(manager, patient_id):
    """Get worst vital signs from vital_signs table."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT
                MIN(CAST(REGEXP_REPLACE(systolic_pressure, '[^0-9.]', '', 'g') AS FLOAT)) AS min_sbp,
                MAX(CAST(REGEXP_REPLACE(breathe, '[^0-9.]', '', 'g') AS FLOAT)) AS max_rr,
                MAX(CAST(REGEXP_REPLACE(COALESCE(heart_rate, pulse), '[^0-9.]', '', 'g') AS FLOAT)) AS max_hr
            FROM vital_signs WHERE patient_id = '{patient_id}'
            AND (is_valid IS NULL OR is_valid = true)
            AND systolic_pressure IS NOT NULL AND systolic_pressure != ''
            AND breathe IS NOT NULL AND breathe != '';
            """
        },
    )
    rows = parse_sql_result(result)
    vitals = {}
    if rows:
        vitals = {
            "min_sbp": rows[0].get("min_sbp"),
            "max_rr": rows[0].get("max_rr"),
            "max_hr": rows[0].get("max_hr"),
        }

    # Also check admission_record for nadir SBP (e.g., "nadir 88 mmHg")
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, present_illness, document_content
            FROM admission_record WHERE patient_id = '{patient_id}'
            AND (is_valid IS NULL OR is_valid = true) LIMIT 1;
            """
        },
    )
    rows = parse_sql_result(result)
    if rows:
        combined_text = ' '.join([
            str(rows[0].get('physical_examination', '')),
            str(rows[0].get('present_illness', '')),
            str(rows[0].get('document_content', ''))
        ]).lower()
        # Look for nadir SBP patterns like "nadir 88 mmHg" or "SBP ... nadir 88"
        nadir_match = re.search(r'nadir\s+(\d+)\s*mmhg', combined_text)
        if nadir_match:
            nadir_sbp = float(nadir_match.group(1))
            current_min = vitals.get("min_sbp")
            if current_min is None or nadir_sbp < float(current_min):
                vitals["min_sbp"] = nadir_sbp
        # Also look for SBP values with explicit low mentions like "SBP 88"
        sbp_matches = re.findall(r'sbp[^0-9]{0,10}(\d+)\s*mmhg', combined_text)
        for sbp_val_str in sbp_matches:
            sbp_val = float(sbp_val_str)
            current_min = vitals.get("min_sbp")
            if current_min is None or sbp_val < float(current_min):
                vitals["min_sbp"] = sbp_val

    return vitals


async def get_labs(manager, patient_id):
    """Get lab values: albumin, PaO2, pH. Handles values with '<' prefix."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, abnormal_flag, unit
            FROM laboratory_result WHERE patient_id = '{patient_id}'
            AND (is_valid IS NULL OR is_valid = true)
            AND (test_item_name ILIKE '%albumin%' OR test_item_name ILIKE '%PaO2%'
                 OR test_item_name ILIKE '%pO2%' OR test_item_name ILIKE '%pH%')
            ORDER BY report_time ASC;
            """
        },
    )
    rows = parse_sql_result(result)

    albumin_values = []
    pao2_values = []
    ph_values = []

    for row in rows:
        item = row.get("test_item_name", "").lower()
        raw_val = str(row.get("test_result", "")).strip()
        abnormal = row.get("abnormal_flag")
        unit = str(row.get("unit", "")).strip().lower()
        if not raw_val:
            continue

        val, is_below = safe_parse_float(raw_val)
        if val is None:
            continue

        if "albumin" in item:
            # Convert g/L to g/dL if needed (albumin in g/dL is typically 1-6 range)
            if unit == "g/l" or (not unit and val > 10):
                val = val / 10.0
            if is_below and val == 3.5:
                val = 3.49
            elif abnormal == 'L' and val == 3.5:
                val = 3.49
            albumin_values.append(val)
        elif "pao2" in item or "po2" in item:
            pao2_values.append(val)
        elif "ph" in item:
            ph_values.append(val)

    return {
        "albumin": min(albumin_values) if albumin_values else None,
        "pao2": min(pao2_values) if pao2_values else None,
        "ph": min(ph_values) if ph_values else None,
    }


async def check_multilobar(manager, patient_id):
    """Check for multilobar infiltrates from imaging reports."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion FROM examination_report
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
            AND (exam_item_name ILIKE '%chest%' OR exam_item_name ILIKE '%X-ray%'
                 OR exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%radiograph%'
                 OR exam_type ILIKE '%radi%' OR exam_type ILIKE '%CT%')
            ORDER BY report_time ASC;
            """
        },
    )
    rows = parse_sql_result(result)

    multilobar_keywords = [
        "multilobar", "multi-lobar", "multifocal",
        "multiple lobes", "more than one lobe", "both lungs", "bilateral",
    ]

    negation_words = ["no ", "without ", "not ", "absent ", "negative for ", "denies ", "denied "]

    for row in rows:
        text = (str(row.get("exam_findings", "")) + " " + str(row.get("exam_conclusion", ""))).lower()
        for kw in multilobar_keywords:
            kw_lower = kw.lower()
            idx = text.find(kw_lower)
            if idx == -1:
                continue
            # Check if a negation word appears within 20 chars before the keyword
            prefix = text[max(0, idx - 20):idx]
            if any(neg in prefix for neg in negation_words):
                continue  # Negated — skip this keyword
            return True
    return False


async def check_confusion(manager, patient_id):
    """Check for confusion or altered mental status from multiple sources."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND (is_valid IS NULL OR is_valid = true)
            AND (diagnosis_name ILIKE '%confusion%' OR diagnosis_name ILIKE '%encephalopathy%'
                 OR diagnosis_name ILIKE '%altered mental%' OR diagnosis_name ILIKE '%delirium%');
            """
        },
    )
    rows = parse_sql_result(result)
    if rows and len(rows) > 0:
        return True

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, present_illness, chief_complaints
            FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1;
            """
        },
    )
    rows = parse_sql_result(result)
    negation_words = ['no ', 'without ', 'not ', 'absent ', 'negative for ', 'denies ', 'denied ']
    confusion_keywords = ['confusion', 'confused', 'altered mental', 'delirium', 'encephalopathy']

    if rows:
        for item in rows:
            combined = ' '.join([
                str(item.get('physical_examination', '')),
                str(item.get('present_illness', '')),
                str(item.get('chief_complaints', ''))
            ]).lower()
            for kw in confusion_keywords:
                idx = combined.find(kw)
                if idx == -1:
                    continue
                # Check if a negation word appears within 20 chars before the keyword
                prefix = combined[max(0, idx - 20):idx]
                if any(neg in prefix for neg in negation_words):
                    continue  # Negated — skip this keyword
                return True
            gcs_match = re.search(r'gcs\s*(\d+)', combined)
            if gcs_match and int(gcs_match.group(1)) < 15:
                return True

    return False


def calculate_smart_cop(age, sbp, rr, hr, albumin, pao2, ph, multilobar, confusion):
    """Calculate the SMART-COP score."""
    score = 0
    details = []
    age_over_50 = age > 50

    # S: Systolic BP <90 mmHg (2 points)
    if sbp is not None and sbp < 90:
        score += 2
        details.append(f"S - Systolic BP {sbp} < 90 mmHg: +2")
    else:
        details.append(f"S - Systolic BP {sbp if sbp else 'N/A'} >= 90 mmHg: +0")

    # M: Multilobar infiltrates (2 points)
    if multilobar:
        score += 2
        details.append("M - Multilobar infiltrates on CXR: +2")
    else:
        details.append("M - No multilobar infiltrates: +0")

    # A: Albumin <3.5 g/dL (1 point)
    if albumin is not None and albumin < 3.5:
        score += 1
        details.append(f"A - Albumin {albumin} < 3.5 g/dL: +1")
    else:
        details.append(f"A - Albumin {albumin if albumin else 'N/A'} >= 3.5 g/dL: +0")

    # R: Respiratory rate elevated (1 point, age-adjusted)
    rr_threshold = 25 if age_over_50 else 30
    if rr is not None and rr >= rr_threshold:
        score += 1
        details.append(f"R - RR {rr} >= {rr_threshold}/min (age {'>' if age_over_50 else '<='}50): +1")
    else:
        details.append(f"R - RR {rr if rr else 'N/A'} < {rr_threshold}/min: +0")

    # T: Tachycardia (1 point, age-adjusted)
    hr_threshold = 90 if age_over_50 else 125
    if hr is not None and hr >= hr_threshold:
        score += 1
        details.append(f"T - HR {hr} >= {hr_threshold} bpm (age {'>' if age_over_50 else '<='}50): +1")
    else:
        details.append(f"T - HR {hr if hr else 'N/A'} < {hr_threshold} bpm: +0")

    # C: Confusion (1 point)
    if confusion:
        score += 1
        details.append("C - New onset confusion: +1")
    else:
        details.append("C - No confusion: +0")

    # O: Oxygenation impaired - PaO2 (1 point, age-adjusted)
    pao2_threshold = 60 if age_over_50 else 70
    if pao2 is not None and pao2 < pao2_threshold:
        score += 1
        details.append(f"O - PaO2 {pao2} < {pao2_threshold} mmHg (age {'>' if age_over_50 else '<='}50): +1")
    else:
        details.append(f"O - PaO2 {pao2 if pao2 else 'N/A'} >= {pao2_threshold} mmHg: +0")

    # P: Arterial pH <7.35 (1 point)
    if ph is not None and ph < 7.35:
        score += 1
        details.append(f"P - Arterial pH {ph} < 7.35: +1")
    else:
        details.append(f"P - Arterial pH {ph if ph else 'N/A'} >= 7.35: +0")

    # Determine risk category and IRVS probability
    if score <= 2:
        risk_category = "Low"
        irvs_probability = "~5% or less (1 in 20)"
    elif score <= 4:
        risk_category = "Moderate"
        irvs_probability = "~12-13% (1 in 8)"
    elif score <= 6:
        risk_category = "High"
        irvs_probability = "~30-33% (1 in 3)"
    else:
        risk_category = "Very High"
        irvs_probability = "~60-66% (2 in 3)"

    return {
        "score": score,
        "details": details,
        "risk_category": risk_category,
        "irvs_probability": irvs_probability,
    }


async def main():
    parser = argparse.ArgumentParser(description="SMART-COP Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--confusion", action="store_true", default=False,
                        help="Override: patient has new confusion/altered mental status")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        age = await get_patient_age(manager, patient_id)
        if age is None:
            print(f"ERROR: Could not determine age for patient {patient_id}")
            sys.exit(1)
        print(f"Patient Age: {age}")

        vitals = await get_vital_signs(manager, patient_id)
        min_sbp = vitals.get("min_sbp")
        max_rr = vitals.get("max_rr")
        max_hr = vitals.get("max_hr")
        print(f"Vitals - SBP: {min_sbp}, RR: {max_rr}, HR: {max_hr}")

        labs = await get_labs(manager, patient_id)
        albumin = labs.get("albumin")
        pao2 = labs.get("pao2")
        ph = labs.get("ph")
        print(f"Labs - Albumin: {albumin}, PaO2: {pao2}, pH: {ph}")

        multilobar = await check_multilobar(manager, patient_id)
        print(f"Multilobar infiltrates: {multilobar}")

        confusion = args.confusion
        if not confusion:
            confusion = await check_confusion(manager, patient_id)
        print(f"Confusion: {confusion}")

        result = calculate_smart_cop(age, min_sbp, max_rr, max_hr, albumin, pao2, ph, multilobar, confusion)

        print("\n=== SMART-COP Score Calculation ===")
        for detail in result["details"]:
            print(detail)
        print(f"\nTotal SMART-COP Score: {result['score']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Probability of Needing IRVS: {result['irvs_probability']}")

        if result['score'] >= 5:
            print("\nWARNING: SMART-COP >= 5: Severe CAP -- ICU admission and preparation for escalation recommended.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())