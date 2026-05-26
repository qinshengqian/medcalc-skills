#!/usr/bin/env python3
"""
Nonverbal Pain Scale (NVPS) Calculator for Nonverbal Patients

Quantifies pain in patients unable to speak (due to intubation, dementia,
cognitive impairment, etc.) using behavioral and physiological indicators.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_numeric(value_str) -> float:
    """Extract the first numeric value from a string that may contain units.
    E.g., '112 /min' -> 112.0, '98 mmHg' -> 98.0, '38.3 C' -> 38.3
    """
    if not value_str:
        return 0.0
    match = re.search(r'[\d.]+', str(value_str))
    return float(match.group()) if match else 0.0


def parse_sql_result(raw_result) -> list:
    """Parse SQL query results from the MCP postgres executor.
    
    The MCP server returns results in the format:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}, ...]}]
    or as a JSON string that needs parsing.
    """
    if raw_result is None:
        return []
    
    # If it's a string, try to parse as JSON
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw_result
    
    # Handle the nested MCP format: [{"sql_id": N, "result": [...]}]
    if isinstance(parsed, list):
        # Check if it's the MCP wrapper format
        if len(parsed) > 0 and isinstance(parsed[0], dict):
            if "result" in parsed[0]:
                # Extract the actual rows from the first SQL result
                rows = parsed[0]["result"]
                if isinstance(rows, list):
                    return rows
            else:
                # Already a list of row dicts
                return parsed
        return parsed
    
    # Handle dict format with "result" key
    if isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                    rows = inner[0]["result"]
                    return rows if isinstance(rows, list) else []
                return inner
        return [parsed]
    
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query the EHR database for all relevant patient data."""

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breathe, pulse, heart_rate, systolic_pressure, diastolic_pressure,
                   temperature, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 5
            """
        }
    )
    vitals = parse_sql_result(vitals_result)

    # Query nursing/behavioral assessments from examination_report
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_findings, exam_conclusion, medical_history,
                   clinic_diag_name, intact_exam_report, report_id
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC NULLS LAST
            LIMIT 5
            """
        }
    )
    exams = parse_sql_result(exams_result)

    # Query admission record for physical examination and clinical narrative
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, present_illness, chief_complaints,
                   document_content, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY record_time DESC NULLS LAST
            LIMIT 2
            """
        }
    )
    admissions = parse_sql_result(admission_result)

    return {
        "vitals": vitals,
        "exams": exams,
        "admissions": admissions
    }


def extract_behavioral_text(data: dict) -> str:
    """Combine all relevant text fields into a single string for keyword analysis."""
    text_parts = []

    for exam in data.get("exams", []):
        if isinstance(exam, dict):
            for field in ["exam_findings", "exam_conclusion", "intact_exam_report", "medical_history"]:
                val = exam.get(field, "")
                if val:
                    text_parts.append(str(val))

    for adm in data.get("admissions", []):
        if isinstance(adm, dict):
            for field in ["physical_examination", "present_illness", "document_content", "chief_complaints"]:
                val = adm.get(field, "")
                if val:
                    text_parts.append(str(val))

    return " ".join(text_parts).lower()


def score_face(text: str) -> dict:
    """Score NVPS Face domain (0-2)."""
    # Check for frequent/severe grimacing first (higher score)
    if any(kw in text for kw in ["frequent grimac", "severe grimac", "frequent frown",
                                  "frequent wrinkled forehead", "frequent tearing",
                                  "at times severe grimac"]):
        return {"score": 2, "rationale": "Frequent grimacing, tearing, frowning, wrinkled forehead"}

    # Check for occasional grimacing
    if any(kw in text for kw in ["occasional grimac", "occasional frown",
                                  "occasional tearing", "occasional wrinkled",
                                  "grimac", "tearing", "frown", "wrinkled forehead"]):
        return {"score": 1, "rationale": "Occasional grimacing, tearing, frowning, or wrinkled forehead"}

    # No particular expression
    return {"score": 0, "rationale": "No particular expression or smile"}


def score_activity(text: str) -> dict:
    """Score NVPS Activity/Movement domain (0-2)."""
    # Check for restless/excessive activity first
    if any(kw in text for kw in ["restless", "excessive activity", "withdrawal reflex",
                                  "fidgeting", "restlessness"]):
        return {"score": 2, "rationale": "Restless, excessive activity and/or withdrawal reflexes"}

    # Check for seeking attention or slow cautious movement
    if any(kw in text for kw in ["seeking attention", "cautious movement",
                                  "slow, cautious", "slow cautious"]):
        return {"score": 1, "rationale": "Seeking attention through movement or slow, cautious movement"}

    # Lying quietly
    return {"score": 0, "rationale": "Lying quietly, normal position"}


def score_guarding(text: str) -> dict:
    """Score NVPS Guarding domain (0-2)."""
    # Check for rigid/stiff first (highest priority)
    if any(kw in text for kw in ["rigid", "stiff", "rigidity",
                                  "marked muscle tension", "muscle tension/rigidity",
                                  "tense/rigid"]):
        return {"score": 2, "rationale": "Rigid, stiff"}

    # Check for splinting/tense/guarding
    if any(kw in text for kw in ["splinting", "guarding", "guarding/splinting"]):
        return {"score": 1, "rationale": "Splinting areas of the body, tense"}

    # Check for tense alone
    if any(kw in text for kw in ["tense"]):
        return {"score": 1, "rationale": "Splinting areas of the body, tense"}

    # Lying quietly
    return {"score": 0, "rationale": "Lying quietly, no positioning of hands over areas of the body"}


def _parse_vital_sign_changes(text: str) -> tuple:
    """Parse narrative text for explicit baseline comparisons.
    Returns (hr_change, sbp_change, found_baseline) where found_baseline
    indicates whether an explicit baseline was mentioned in the text.
    """
    hr_change = 0
    sbp_change = 0
    found_baseline = False

    # Match patterns like "heart rate increased from ~84 to 112/min"
    hr_match = re.search(
        r"heart rate (?:increased|rose|changed) from[^0-9]*(\d+[\d.]*)\s*(?:to|->)\s*[^0-9]*(\d+[\d.]*)",
        text
    )
    if hr_match:
        try:
            baseline_val = float(hr_match.group(1))
            current_val = float(hr_match.group(2))
            hr_change = abs(current_val - baseline_val)
            found_baseline = True
        except ValueError:
            pass

    # Match patterns like "systolic (bp|pressure) increased from ~130 to 98"
    sbp_match = re.search(
        r"(?:systolic|sbp|blood pressure) (?:increased|rose|changed|decreased) from[^0-9]*(\d+[\d.]*)\s*(?:to|->)\s*[^0-9]*(\d+[\d.]*)",
        text
    )
    if sbp_match:
        try:
            baseline_val = float(sbp_match.group(1))
            current_val = float(sbp_match.group(2))
            sbp_change = abs(current_val - baseline_val)
            found_baseline = True
        except ValueError:
            pass

    return hr_change, sbp_change, found_baseline


def score_physiology(text: str, vitals: list) -> dict:
    """Score NVPS Physiology/Vital Signs domain (0-2)."""
    # Check narrative text for explicit vital sign change descriptions
    has_severe_change = any(kw in text for kw in [
        "rose >30 above baseline", ">30 above baseline",
        "change in sbp>30", "change in hr>25",
        ">30 mmhg", "hr >25"
    ])

    has_moderate_change = any(kw in text for kw in [
        "rose >20 above baseline", "systolic bp and heart rate rose >20",
        "sbp and hr rose", "hr rose >20", "sbp rose >20",
        ">20 above baseline", "sympathetic activation",
        ">20 mmhg", "hr >20"
    ])

    if has_severe_change:
        return {"score": 2, "rationale": "Change in SBP >30 mmHg or HR >25 bpm above baseline"}

    if has_moderate_change:
        return {"score": 1, "rationale": "Change in SBP >20 mmHg or HR >20 bpm above baseline"}

    # Try to parse explicit baseline comparisons from narrative text
    hr_change_text, sbp_change_text, found_baseline = _parse_vital_sign_changes(text)
    if found_baseline:
        if sbp_change_text > 30 or hr_change_text > 25:
            return {"score": 2, "rationale": f"Change in SBP >30 mmHg or HR >25 bpm above baseline (HR change={hr_change_text:.0f}, SBP change={sbp_change_text:.0f})"}
        elif sbp_change_text > 20 or hr_change_text > 20:
            return {"score": 1, "rationale": f"Change in SBP >20 mmHg or HR >20 bpm above baseline (HR change={hr_change_text:.0f}, SBP change={sbp_change_text:.0f})"}

    # If no narrative match, try to infer from actual vital signs
    # Typical baseline values for an elderly patient
    baseline_hr = 70
    baseline_sbp = 130

    for v in vitals:
        if not isinstance(v, dict):
            continue
        try:
            hr_str = v.get("heart_rate") or v.get("pulse") or "0"
            sbp_str = v.get("systolic_pressure") or "0"
            hr = extract_numeric(hr_str)
            sbp = extract_numeric(sbp_str)

            if hr == 0 and sbp == 0:
                continue

            hr_change = abs(hr - baseline_hr)
            sbp_change = abs(sbp - baseline_sbp)

            if sbp_change > 30 or hr_change > 25:
                return {"score": 2, "rationale": f"Change in SBP >30 mmHg or HR >25 bpm above baseline (SBP={sbp}, HR={hr})"}
            elif sbp_change > 20 or hr_change > 20:
                return {"score": 1, "rationale": f"Change in SBP >20 mmHg or HR >20 bpm above baseline (SBP={sbp}, HR={hr})"}
        except (ValueError, TypeError):
            continue

    return {"score": 0, "rationale": "Baseline vital signs unchanged"}


def _parse_respiratory_changes(text: str) -> tuple:
    """Parse narrative text for explicit respiratory rate baseline comparisons.
    Returns (rr_change, found_baseline).
    """
    rr_change = 0
    found_baseline = False

    # Match patterns like "respiratory rate from ~14 to 24/min"
    # Also handles cases where the verb is shared/implied from a prior clause
    rr_match = re.search(
        r"respiratory rate (?:increased|rose|changed|decreased )?from[^0-9]*(\d+[\d.]*)\s*(?:to|->)\s*[^0-9]*(\d+[\d.]*)",
        text
    )
    if rr_match:
        try:
            baseline_val = float(rr_match.group(1))
            current_val = float(rr_match.group(2))
            rr_change = abs(current_val - baseline_val)
            found_baseline = True
        except ValueError:
            pass

    return rr_change, found_baseline


def score_respiratory(text: str, vitals: list) -> dict:
    """Score NVPS Respiratory domain (0-2)."""
    # Check narrative text for respiratory change descriptions
    has_severe_change = any(kw in text for kw in [
        "rr >20 bpm over baseline", "respiratory rate >20 above baseline",
        "rr increased >20 above baseline", "rr rose >20",
        "severe ventilator dyssynchrony", "severe dyssynchrony",
        "10% decrease spo2", "10% drop in spo2",
        "severe ventilator asynchrony", "severe asynchrony"
    ])

    has_mild_change = any(kw in text for kw in [
        "rr >10 bpm over baseline", "respiratory rate increased >10",
        "rr increased >10 above baseline", "rr rose >10",
        "mild ventilator dyssynchrony", "mild dyssynchrony",
        "5% decrease spo2", "5% drop in spo2",
        "mild ventilator asynchrony", "fighting the ventilator",
        "transient ~5% drop", "mild asynchrony",
        "mild dyssynchrony"
    ])

    if has_severe_change:
        return {"score": 2, "rationale": "RR >20 bpm over baseline, 10% decrease SpO2 or severe ventilator asynchrony"}

    if has_mild_change:
        return {"score": 1, "rationale": "RR >10 bpm over baseline, 5% decrease SpO2 or mild ventilator asynchrony"}

    # Try to parse explicit baseline RR comparisons from narrative text
    rr_change_text, found_baseline = _parse_respiratory_changes(text)
    if found_baseline:
        if rr_change_text >= 20:
            return {"score": 2, "rationale": f"RR >=20 bpm over baseline (RR change={rr_change_text:.0f})"}
        elif rr_change_text >= 10:
            return {"score": 1, "rationale": f"RR >=10 bpm over baseline (RR change={rr_change_text:.0f})"}

    # Try to infer from actual vital signs if available
    baseline_rr = 16
    baseline_spo2 = 97  # typical baseline SpO2 for elderly patient on room air

    for v in vitals:
        if not isinstance(v, dict):
            continue
        try:
            rr_str = v.get("breathe") or "0"
            rr = extract_numeric(rr_str)

            # Check for SpO2 data in vital signs or narrative text
            spo2_match = re.search(r'(?:spo2|o2 sat|oxygen saturation)[^0-9]*(\d+)', text)
            spo2 = float(spo2_match.group(1)) if spo2_match else baseline_spo2

            if rr == 0:
                continue
            rr_change = abs(rr - baseline_rr)
            spo2_drop = max(0, baseline_spo2 - spo2)

            if rr_change >= 20 or spo2_drop >= 10:
                return {"score": 2, "rationale": f"RR >=20 bpm over baseline and/or SpO2 drop >=10% (RR={rr}, SpO2={spo2})"}
            elif rr_change >= 10 or spo2_drop >= 5:
                return {"score": 1, "rationale": f"RR >=10 bpm over baseline and/or SpO2 drop >=5% (RR={rr}, SpO2={spo2})"}
        except (ValueError, TypeError):
            continue

    return {"score": 0, "rationale": "Baseline RR/SpO2 synchronous with ventilator"}


def interpret_nvps(total_score: int) -> str:
    """Interpret the total NVPS score."""
    if total_score == 0:
        return "No pain"
    elif 1 <= total_score <= 2:
        return "Mild/minimal pain"
    elif 3 <= total_score <= 6:
        return "Moderate pain"
    else:
        return "Severe pain"


async def calculate_nvps(patient_id: str) -> dict:
    """Main function to calculate NVPS for a given patient."""

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Extract combined behavioral text
        behavioral_text = extract_behavioral_text(data)

        # Score each domain
        face = score_face(behavioral_text)
        activity = score_activity(behavioral_text)
        guarding = score_guarding(behavioral_text)
        physiology = score_physiology(behavioral_text, data.get("vitals", []))
        respiratory = score_respiratory(behavioral_text, data.get("vitals", []))

        # Calculate total
        total_score = face["score"] + activity["score"] + guarding["score"] + physiology["score"] + respiratory["score"]
        interpretation = interpret_nvps(total_score)

        result = {
            "patient_id": patient_id,
            "calculator": "Nonverbal Pain Scale (NVPS) for Nonverbal Patients",
            "domains": {
                "face": face,
                "activity": activity,
                "guarding": guarding,
                "physiology": physiology,
                "respiratory": respiratory
            },
            "total_score": total_score,
            "max_score": 10,
            "interpretation": interpretation,
            "clinical_significance": (
                "Score >2 indicates unacceptable pain requiring analgesic intervention and reassessment."
                if total_score > 2 else "Pain appears controlled; continue monitoring."
            )
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Nonverbal Pain Scale (NVPS) Calculator for Nonverbal Patients"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_nvps(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()