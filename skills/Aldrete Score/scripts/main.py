#!/usr/bin/env python3
"""
Aldrete Score Calculator

Calculates the Aldrete Score (Post-Anesthesia Recovery Score) for PACU
discharge readiness assessment across 5 domains:
  - Activity (0-2)
  - Respiration (0-2)
  - Circulation (0-2)
  - Consciousness (0-2)
  - Oxygen Saturation (0-2)

Total score range: 0-10. Score >= 9 indicates discharge readiness.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_db(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    raw = result if isinstance(result, str) else json.dumps(result)
    try:
        parsed = json.loads(raw)
        # Result format: [{"sql_id": 0, "result": [{...rows...}]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                inner = first["result"]
                if isinstance(inner, str):
                    return json.loads(inner)
                return inner if isinstance(inner, list) else [inner]
        if isinstance(parsed, dict) and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                return json.loads(inner)
            return inner if isinstance(inner, list) else [inner]
        return parsed if isinstance(parsed, list) else [parsed]
    except (json.JSONDecodeError, TypeError):
        return []


def score_activity(physical_exam: str, intact_exam: str) -> int:
    """
    Score Activity domain (0-2):
    2 = Moves all extremities voluntarily / on command
    1 = Moves two extremities voluntarily
    0 = Unable to move extremities
    """
    text = f"{physical_exam} {intact_exam}".lower()
    # Check for moving all 4 extremities (score 2)
    if re.search(r"mov(?:e|es|ing)\s+all\s+(?:four\s+)?extremit", text):
        return 2
    if re.search(r"to\s+move\s+all\s+(?:four\s+)?extremit", text):
        return 2
    if re.search(r"all\s+(?:four\s+)?extremit.*mov", text):
        return 2
    # Check for moving 2 extremities (score 1)
    if re.search(r"mov(?:e|es|ing)\s+(?:two|2)\s+extremit", text):
        return 1
    if re.search(r"unable|cannot|no\s+movement|paralyz", text):
        return 0
    # Fallback: if moves extremities mentioned without qualifier
    if re.search(r"mov(?:e|es|ing)\s+extremit", text):
        return 2
    return 0


def score_respiration(physical_exam: str, intact_exam: str, abg_data: dict) -> int:
    """
    Score Respiration domain (0-2):
    2 = Breathes deeply and coughs freely
    1 = Dyspneic, shallow, or limited breathing
    0 = Apneic
    """
    text = f"{physical_exam} {intact_exam}".lower()
    # Check for apneic first
    if re.search(r"apne", text):
        return 0
    # Check for improvement after weaning (deep breathing, unlabored)
    has_deep = bool(re.search(r"deep.*(?:breath|unlabored)|breath.*deep|breathes?\s+deeply|breathing\s+deep", text))
    has_cough = bool(re.search(r"effective\s+cough|coughs?\s+freely|cough\s+on\s+command", text))
    lungs_clear = bool(re.search(r"lungs?\s+clear|breath\s+sounds?\s+clear", text))
    weaned = bool(re.search(r"wean|on\s+room\s+air", text))
    # If weaned with deep breathing and/or effective cough, score 2
    if (has_deep and (has_cough or lungs_clear)) or (has_deep and weaned):
        return 2
    if has_deep or has_cough:
        return 2
    # Check for dyspnea or shallow breathing (score 1)
    if re.search(r"dyspn|shallow|limited\s+breath", text):
        # But if also mentions improvement (deep breathing after weaning), score 2
        if re.search(r"wean.*deep|deep.*unlabored|room\s+air.*deep|reassessment.*deep", text):
            return 2
        return 1
    # Check ABG for normal values as fallback
    ph = abg_data.get("ph")
    paco2 = abg_data.get("paco2")
    if ph is not None and paco2 is not None:
        if 7.35 <= ph <= 7.45 and 35 <= paco2 <= 45:
            return 2
    return 0


def score_circulation(current_sbp: float, current_dbp: float, baseline_sbp: float, baseline_dbp: float) -> int:
    """
    Score Circulation domain (0-2):
    2 = BP within ±20% of pre-anesthetic baseline
    1 = BP ±20-50% of pre-anesthetic baseline
    0 = BP ±50% from pre-anesthetic baseline
    """
    # Use systolic BP for comparison primarily
    if baseline_sbp == 0:
        return 0
    pct_change = abs(current_sbp - baseline_sbp) / baseline_sbp * 100
    if pct_change <= 20:
        return 2
    elif pct_change <= 50:
        return 1
    else:
        return 0


def score_consciousness(physical_exam: str, intact_exam: str) -> int:
    """
    Score Consciousness domain (0-2):
    2 = Fully awake
    1 = Arousable on calling
    0 = Not responding
    """
    text = f"{physical_exam} {intact_exam}".lower()
    if re.search(r"fully\s+awake|awake\s+and\s+follow|awake.*command|follows?\s+commands?.*awake", text):
        return 2
    if re.search(r"arousable|responds?\s+to\s+call|calls?\s+awake|easily\s+aroused", text):
        return 1
    if re.search(r"not\s+respond|unresponsive|comatose|no\s+response", text):
        return 0
    # If just "awake" is mentioned without negative qualifiers
    if re.search(r"\bawake\b", text):
        return 2
    return 0


def score_oxygen_saturation(physical_exam: str, intact_exam: str, spo2_value: float = None) -> int:
    """
    Score Oxygen Saturation domain (0-2):
    2 = SpO2 >= 92% on room air
    1 = SpO2 requires supplemental oxygen to maintain >= 90%
    0 = SpO2 < 90% even with supplemental oxygen
    """
    text = f"{physical_exam} {intact_exam}".lower()

    # Try to find SpO2 on room air first
    # Pattern: "SpO2 94% on room air" or "room air ... SpO2 94%"
    room_air_spo2 = None

    # Direct pattern: spo2 XX% on room air
    m = re.search(r"spo2\s*(\d{2,3})(?:\s*%)?\s*(?:on|via)\s+room\s+air", text)
    if m:
        room_air_spo2 = int(m.group(1))
    else:
        # Pattern: on room air ... spo2 XX%
        m = re.search(r"room\s+air[^.]*spo2[^.]*?(\d{2,3})(?:\s*%)?", text)
        if m:
            room_air_spo2 = int(m.group(1))
        else:
            # Pattern: spo2 XX% ... room air
            m = re.search(r"spo2\s*(\d{2,3})(?:\s*%)?[^.]*room\s+air", text)
            if m:
                room_air_spo2 = int(m.group(1))

    if room_air_spo2 is not None:
        if room_air_spo2 >= 92:
            return 2
        elif room_air_spo2 >= 90:
            return 1
        else:
            return 0

    # If spo2_value provided directly
    if spo2_value is not None:
        # Check if patient is on room air
        on_room_air = bool(re.search(r"room\s+air", text))
        if on_room_air and spo2_value >= 92:
            return 2
        elif spo2_value >= 90:
            return 1
        else:
            return 0

    # Check if on supplemental O2 with adequate SpO2
    spo2_matches = re.findall(r"spo2\s*(?:of\s*)?(\d{2,3})(?:\s*%)?", text)
    if spo2_matches:
        spo2 = int(spo2_matches[-1])
        on_room_air = bool(re.search(r"room\s+air", text))
        if on_room_air and spo2 >= 92:
            return 2
        elif spo2 >= 90:
            return 1
        return 0

    # If explicit room air and SpO2 >= 92 mentioned
    if re.search(r"room\s+air.*(?:maintain|saturation|spo2).*9[2-9]", text):
        return 2
    if re.search(r"supplement|cannula|mask|nasal", text):
        return 1
    return 0


def extract_baseline_bp(physical_exam: str) -> tuple:
    """Extract baseline BP from clinical text."""
    text = physical_exam.lower()
    # Look for baseline BP pattern
    patterns = [
        r"baseline\s+(\d+)\s*/\s*(\d+)",
        r"pre-?op(?:erative)?[^.]*?(\d{2,3})\s*/\s*(\d{2,3})",
        r"baseline[^.]*?(\d{2,3})\s*/\s*(\d{2,3})",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return float(match.group(1)), float(match.group(2))
    return None, None


def extract_spo2(text: str) -> float:
    """Extract SpO2 value from clinical text."""
    spo2_matches = re.findall(r"spo2[^.]*?(\d{2,3})(?:\s*%)?", text.lower())
    if spo2_matches:
        return float(spo2_matches[-1])
    return None


async def calculate_aldrete(patient_id: str) -> dict:
    """Calculate the Aldrete Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query vital signs for current BP
        vs_rows = await query_db(manager,
            f"""SELECT systolic_pressure, diastolic_pressure
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC NULLS LAST
                LIMIT 5""")

        # Query admission record for clinical descriptions
        adm_rows = await query_db(manager,
            f"""SELECT physical_examination, intact_physical_examination
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                LIMIT 1""")

        # Query laboratory results for ABG
        lab_rows = await query_db(manager,
            f"""SELECT test_item_name, test_result
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND test_report_name ILIKE '%Arterial Blood Gas%'
                LIMIT 10""")

        # Query examination report for detailed PACU findings
        exam_rows = await query_db(manager,
            f"""SELECT exam_findings, intact_exam_report, summary_note
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                LIMIT 1""")

        # Extract clinical text from all sources
        physical_exam = ""
        intact_exam = ""
        exam_findings = ""
        if adm_rows:
            physical_exam = adm_rows[0].get("physical_examination", "") or ""
            intact_exam = adm_rows[0].get("intact_physical_examination", "") or ""
        if exam_rows:
            exam_findings = exam_rows[0].get("exam_findings", "") or ""
            intact_exam_report = exam_rows[0].get("intact_exam_report", "") or ""
            # Merge exam report text into intact_exam for comprehensive parsing
            intact_exam = f"{intact_exam} {exam_findings} {intact_exam_report}"

        # Get current BP (use the most recent reading)
        current_sbp = None
        current_dbp = None
        if vs_rows:
            for row in vs_rows:
                sbp = row.get("systolic_pressure")
                dbp = row.get("diastolic_pressure")
                if sbp and dbp:
                    current_sbp = float(sbp)
                    current_dbp = float(dbp)
                    break

        # Get baseline BP from clinical text
        baseline_sbp, baseline_dbp = extract_baseline_bp(physical_exam)

        # Parse ABG data
        abg_data = {}
        for row in lab_rows:
            item_name = (row.get("test_item_name", "") or "").lower()
            result_val = row.get("test_result", "")
            try:
                if "ph" in item_name and "ph" == item_name.strip():
                    abg_data["ph"] = float(result_val)
                elif "paco2" in item_name:
                    abg_data["paco2"] = float(result_val)
                elif "hco3" in item_name or "bicarb" in item_name:
                    abg_data["hco3"] = float(result_val)
            except (ValueError, TypeError):
                pass

        # Extract SpO2
        combined_text = f"{physical_exam} {intact_exam}"
        spo2 = extract_spo2(combined_text)

        # Calculate individual domain scores
        activity = score_activity(physical_exam, intact_exam)
        respiration = score_respiration(physical_exam, intact_exam, abg_data)

        # Circulation score
        if current_sbp is not None and baseline_sbp is not None:
            circulation = score_circulation(current_sbp, current_dbp, baseline_sbp, baseline_dbp)
        else:
            circulation = 0

        consciousness = score_consciousness(physical_exam, intact_exam)
        oxygen_sat = score_oxygen_saturation(physical_exam, intact_exam, spo2)

        total = activity + respiration + circulation + consciousness + oxygen_sat

        result = {
            "patient_id": patient_id,
            "activity": {
                "score": activity,
                "description": "Moves all extremities on command" if activity == 2 else "Moves two extremities" if activity == 1 else "Unable to move"
            },
            "respiration": {
                "score": respiration,
                "description": "Breathes deeply and coughs freely" if respiration == 2 else "Dyspneic/shallow breathing" if respiration == 1 else "Apneic"
            },
            "circulation": {
                "score": circulation,
                "current_bp": f"{int(current_sbp)}/{int(current_dbp)}" if current_sbp and current_dbp else "N/A",
                "baseline_bp": f"{int(baseline_sbp)}/{int(baseline_dbp)}" if baseline_sbp and baseline_dbp else "N/A",
                "description": "BP within ±20% of baseline" if circulation == 2 else "BP ±20-50% of baseline" if circulation == 1 else "BP ±>50% from baseline"
            },
            "consciousness": {
                "score": consciousness,
                "description": "Fully awake" if consciousness == 2 else "Arousable on calling" if consciousness == 1 else "Not responding"
            },
            "oxygen_saturation": {
                "score": oxygen_sat,
                "spo2": f"{int(spo2)}%" if spo2 else "N/A",
                "description": "SpO2 ≥92% on room air" if oxygen_sat == 2 else "Needs O2 to maintain ≥90%" if oxygen_sat == 1 else "SpO2 <90% with O2"
            },
            "total_score": total,
            "discharge_ready": total >= 9,
            "interpretation": "Meets PACU discharge criteria (≥9)" if total >= 9 else "Does NOT meet PACU discharge criteria (<9)"
        }

        print(json.dumps(result, indent=2))
        return result

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Aldrete Score for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(calculate_aldrete(args.patient_id))
