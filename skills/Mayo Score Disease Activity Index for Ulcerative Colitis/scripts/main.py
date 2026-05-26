#!/usr/bin/env python3
"""
Mayo Score / Disease Activity Index (DAI) for Ulcerative Colitis Calculator

Calculates the Mayo Score based on four subscales:
1. Stool Frequency (0-3)
2. Rectal Bleeding (0-3)
3. Endoscopic Findings (0-3)
4. Physician's Global Assessment (0-3)

Total score ranges from 0-12.
"""

import argparse
import os
import asyncio
import json
import re
from mymcp.manager import MCPManager


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    def deep_extract(obj):
        """Recursively parse and extract data rows from MCP response."""
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except (json.JSONDecodeError, TypeError):
                return None
        if isinstance(obj, dict):
            if "result" in obj:
                return deep_extract(obj["result"])
            # This might be a data row itself
            return obj
        if isinstance(obj, list):
            if len(obj) == 0:
                return []
            # Check if it's a wrapper like [{"sql_id": 0, "result": [...]}]
            first = obj[0]
            if isinstance(first, dict) and "sql_id" in first and "result" in first:
                return deep_extract(first["result"])
            # Otherwise it's the actual data rows
            return obj
        return obj

    extracted = deep_extract(result)
    if isinstance(extracted, list):
        return extracted
    if isinstance(extracted, dict):
        return [extracted]
    return []


async def get_admission_data(manager: MCPManager, patient_id: str) -> dict:
    """Get admission record data including chief complaints and present illness."""
    sql = f"""
    SELECT chief_complaints, present_illness, physical_examination, admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC LIMIT 1
    """
    rows = await query_sql(manager, sql)
    if rows and isinstance(rows, list) and len(rows) > 0:
        return rows[0] if isinstance(rows[0], dict) else {}
    return {}


async def get_vital_signs(manager: MCPManager, patient_id: str) -> list:
    """Get vital signs including stool frequency."""
    sql = f"""
    SELECT defecate_frequency, temperature, pulse, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC LIMIT 10
    """
    rows = await query_sql(manager, sql)
    return rows if isinstance(rows, list) else []


async def get_examination_reports(manager: MCPManager, patient_id: str) -> list:
    """Get examination reports including endoscopy findings."""
    sql = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY exam_time DESC LIMIT 10
    """
    rows = await query_sql(manager, sql)
    return rows if isinstance(rows, list) else []


def calculate_stool_frequency_score(admission_data: dict, vital_signs: list) -> tuple:
    """
    Calculate stool frequency subscore.
    0 = Normal number of stools for this patient
    1 = 1-2 stools/day more than normal
    2 = 3-4 stools/day more than normal
    3 = ≥5 stools/day more than normal
    """
    baseline_stools = 1  # Default baseline
    current_stools = None
    reasoning = ""

    # Extract baseline from present illness
    present_illness = admission_data.get("present_illness", "") or ""
    chief_complaints = admission_data.get("chief_complaints", "") or ""
    combined = present_illness + " " + chief_complaints

    # Look for baseline stool pattern - various formats
    # First try: "baseline N" where N is the number right after baseline
    baseline_match = re.search(r'baseline\s+(\d+)', combined, re.IGNORECASE)
    if not baseline_match:
        baseline_match = re.search(r'(\d+)\s*/?day\s+.*baseline', combined, re.IGNORECASE)
    if not baseline_match:
        baseline_match = re.search(r'baseline.*?(\d+)\s*/?day', combined, re.IGNORECASE)
    if baseline_match:
        baseline_stools = int(baseline_match.group(1))
        reasoning += f"Baseline stool frequency from clinical notes: {baseline_stools}/day. "
    else:
        reasoning += "Default baseline stool frequency: 1/day. "

    # Try HPI first for current stool count - multiple patterns
    stools_match = re.search(r'now\s+(\d+)\s+blood(?:y)?\s+stools', combined, re.IGNORECASE)
    if not stools_match:
        stools_match = re.search(r'(\d+)\s+blood(?:y)?\s+stools', combined, re.IGNORECASE)
    if not stools_match:
        stools_match = re.search(r'(\d+)\s+stools', combined, re.IGNORECASE)
    if not stools_match:
        # Match patterns like "diarrhea (9/day)" or "9/day"
        stools_match = re.search(r'diarrhea\s*\(?(\d+)/day\)?', combined, re.IGNORECASE)
    if not stools_match:
        stools_match = re.search(r'(\d+)/day', combined, re.IGNORECASE)
    if stools_match:
        current_stools = int(stools_match.group(1))
        reasoning += f"Current stool frequency from clinical notes: {current_stools}/day. "

    # If not found in notes, try vital signs (use most recent value for current assessment)
    if current_stools is None and vital_signs:
        # Vital signs are already sorted DESC by measure_time from SQL
        for vs in vital_signs:
            freq = vs.get("defecate_frequency")
            if freq is not None:
                freq_str = str(freq)
                freq_match = re.search(r'(\d+)', freq_str)
                if freq_match:
                    current_stools = int(freq_match.group(1))
                    reasoning += f"Current stool frequency from vital signs: {current_stools}/day (raw: {freq_str}). "
                    break

    if current_stools is None:
        current_stools = 10  # fallback
        reasoning += "Could not determine current stool frequency; using fallback of 10/day. "

    increase = current_stools - baseline_stools
    reasoning += f"Increase over baseline: {increase} stools/day. "

    if increase >= 5:
        score = 3
    elif increase >= 3:
        score = 2
    elif increase >= 1:
        score = 1
    else:
        score = 0

    reasoning += f"Score: {score} (≥5 above normal = 3; 3-4 = 2; 1-2 = 1; normal = 0)."
    return score, reasoning


def calculate_rectal_bleeding_score(admission_data: dict, exam_reports: list = None) -> tuple:
    """
    Calculate rectal bleeding subscore.
    0 = No blood seen
    1 = Streaks of blood with stool less than half the time
    2 = Obvious blood with stool most of the time
    3 = Blood alone without stool
    """
    present_illness = admission_data.get("present_illness", "") or ""
    chief_complaints = admission_data.get("chief_complaints", "") or ""
    physical_exam = admission_data.get("physical_examination", "") or ""
    combined = (present_illness + " " + chief_complaints + " " + physical_exam).lower()

    # Also check endoscopy findings for bleeding
    endo_text = ""
    if exam_reports:
        for report in exam_reports:
            exam_type = (report.get("exam_type", "") or "").lower()
            if "endoscop" in exam_type or "sigmoidoscop" in (report.get("exam_item_name", "") or "").lower():
                endo_text = ((report.get("exam_findings", "") or "") + " " + (report.get("exam_conclusion", "") or "")).lower()
                break

    all_text = combined + " " + endo_text
    reasoning = ""

    # Check for blood alone without stool
    if re.search(r'blood\s+alone|blood\s+without\s+stool|passing\s+blood\s+alone', all_text):
        score = 3
        reasoning = "Blood alone without stool detected in clinical notes. Score: 3."
    # Check for obvious blood most of the time
    elif re.search(r'blood(?:y)?\s*(?:diarrhea|diarrhoea|stool|stools)', all_text) or \
         re.search(r'(?:obvious|visible|frank)\s+blood', all_text) or \
         re.search(r'bleed', all_text) or \
         re.search(r'hematochezia', all_text):
        score = 2
        reasoning = "Obvious blood with stool most of the time (bloody diarrhea/stools/bleeding noted). Score: 2."
    # Check for streaks of blood less than half the time
    elif re.search(r'streaks?\s+of\s+blood|small\s+amount|occasional\s+blood', all_text):
        score = 1
        reasoning = "Streaks of blood with stool less than half the time. Score: 1."
    elif re.search(r'blood', all_text):
        # Blood mentioned but pattern unclear - default to 2 for bloody stools
        score = 2
        reasoning = "Blood present in stools; pattern suggests obvious blood most of the time based on clinical context. Score: 2."
    else:
        score = 0
        reasoning = "No blood seen in stool. Score: 0."

    return score, reasoning


def calculate_endoscopic_score(examination_reports: list) -> tuple:
    """
    Calculate endoscopic findings subscore.
    0 = Normal or inactive disease
    1 = Mild disease (erythema, decreased vascular pattern, mild friability)
    2 = Moderate disease (marked erythema, absent vascular pattern, friability, erosions)
    3 = Severe disease (spontaneous bleeding, ulceration)
    """
    # Find endoscopy reports
    endo_findings = ""
    endo_conclusion = ""
    for report in examination_reports:
        exam_type = (report.get("exam_type", "") or "").lower()
        exam_item = (report.get("exam_item_name", "") or "").lower()
        if "endoscop" in exam_type or "sigmoidoscop" in exam_item or "colonoscop" in exam_item:
            endo_findings = (report.get("exam_findings", "") or "").lower()
            endo_conclusion = (report.get("exam_conclusion", "") or "").lower()
            break

    if not endo_findings and not endo_conclusion:
        return None, "No endoscopy report found. Endoscopic score cannot be calculated."

    combined = endo_findings + " " + endo_conclusion
    reasoning = f"Endoscopic findings: {endo_findings.strip()}. Conclusion: {endo_conclusion.strip()}. "

    # Score 3: Severe disease - spontaneous bleeding and/or ulceration
    has_ulceration = bool(re.search(r'ulcer(?:ation)?', combined))
    has_spontaneous_bleeding = bool(re.search(r'spontaneous\s+bleed|deep\s+ulcer|severe.*bleed', combined))

    # Score 2: Moderate disease - marked erythema, absent vascular pattern, friability, erosions
    has_marked_erythema = bool(re.search(r'marked\s+erythema', combined))
    has_absent_vascular = bool(re.search(r'(?:absent|complete\s+loss\s+of|loss\s+of)\s+vascular', combined))
    has_friability = bool(re.search(r'friabil', combined))
    has_erosions = bool(re.search(r'erosion', combined))

    # Score 1: Mild disease - erythema, decreased vascular pattern, mild friability
    has_mild_erythema = bool(re.search(r'erythema', combined)) and not has_marked_erythema
    has_decreased_vascular = bool(re.search(r'decreased\s+vascular|reduced\s+vascular', combined))
    has_mild_friability = bool(re.search(r'mild\s+friabil', combined))

    if has_ulceration or has_spontaneous_bleeding:
        score = 3
        reasoning += "Severe disease: ulceration and/or spontaneous bleeding present. Score: 3."
    elif has_marked_erythema and (has_absent_vascular or has_friability or has_erosions):
        score = 2
        reasoning += "Moderate disease: marked erythema with absent vascular pattern, friability, and/or erosions. Score: 2."
    elif has_mild_erythema or has_decreased_vascular or has_mild_friability:
        score = 1
        reasoning += "Mild disease: erythema, decreased vascular pattern, and/or mild friability. Score: 1."
    elif re.search(r'normal|inactive|no.*abnormal', combined):
        score = 0
        reasoning += "Normal or inactive disease. Score: 0."
    else:
        # Default based on severity keywords in conclusion
        if re.search(r'severe', combined):
            score = 3
            reasoning += "Severe disease per endoscopic conclusion. Score: 3."
        elif re.search(r'moderate', combined):
            score = 2
            reasoning += "Moderate disease per endoscopic conclusion. Score: 2."
        elif re.search(r'mild', combined):
            score = 1
            reasoning += "Mild disease per endoscopic conclusion. Score: 1."
        else:
            score = 2  # Default to moderate if unclear
            reasoning += "Endoscopic severity unclear; defaulting to moderate. Score: 2."

    return score, reasoning


def calculate_physician_global_score(admission_data: dict, stool_score: int, bleeding_score: int, endo_score: int) -> tuple:
    """
    Calculate Physician's Global Assessment subscore.
    0 = Normal
    1 = Mild
    2 = Moderate
    3 = Severe
    
    Based on overall clinical impression incorporating symptoms, signs, and lab values.
    """
    present_illness = admission_data.get("present_illness", "") or ""
    physical_exam = admission_data.get("physical_examination", "") or ""
    admission_diag = admission_data.get("admission_diagnosis", "") or ""
    combined = (present_illness + " " + physical_exam + " " + admission_diag).lower()

    reasoning = ""

    # Check for severe indicators
    severe_indicators = 0
    if re.search(r'fever|t 38|temp.*38', combined):
        severe_indicators += 1
    if re.search(r'tachycard|hr 1[1-9]\d|heart rate 1[1-9]\d', combined):
        severe_indicators += 1
    if re.search(r'anemia|hemoglobin.*low|hb.*low', combined):
        severe_indicators += 1
    if re.search(r'dehydra', combined):
        severe_indicators += 1

    # Factor in subscores
    subscore_sum = stool_score + bleeding_score + (endo_score if endo_score is not None else 0)

    # Check for explicit severity description
    if re.search(r'severe', combined) or severe_indicators >= 2 or subscore_sum >= 7:
        score = 3
        reasoning = f"Severe clinical impression: {severe_indicators} severe indicators (fever, tachycardia, anemia, dehydration); " \
                   f"subscore sum = {subscore_sum}. Score: 3."
    elif re.search(r'moderate', combined) or subscore_sum >= 4:
        score = 2
        reasoning = f"Moderate clinical impression: subscore sum = {subscore_sum}. Score: 2."
    elif re.search(r'mild', combined) or subscore_sum >= 2:
        score = 1
        reasoning = f"Mild clinical impression: subscore sum = {subscore_sum}. Score: 1."
    else:
        score = 0
        reasoning = f"Normal/minimal disease activity. Score: 0."

    return score, reasoning


def interpret_mayo_score(total_score: int) -> str:
    """Interpret the total Mayo Score."""
    if total_score <= 1:
        return "Remission"
    elif total_score <= 5:
        return "Mild"
    elif total_score <= 10:
        return "Moderate"
    else:
        return "Severe"


async def calculate_mayo_score(patient_id: str) -> dict:
    """Main function to calculate Mayo Score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch data
        admission_data = await get_admission_data(manager, patient_id)
        vital_signs = await get_vital_signs(manager, patient_id)
        exam_reports = await get_examination_reports(manager, patient_id)

        # Calculate subscores
        stool_score, stool_reasoning = calculate_stool_frequency_score(admission_data, vital_signs)
        bleeding_score, bleeding_reasoning = calculate_rectal_bleeding_score(admission_data, exam_reports)
        endo_score, endo_reasoning = calculate_endoscopic_score(exam_reports)
        pga_score, pga_reasoning = calculate_physician_global_score(
            admission_data, stool_score, bleeding_score, endo_score
        )

        # Calculate total
        endo_val = endo_score if endo_score is not None else 0
        total_score = stool_score + bleeding_score + endo_val + pga_score
        disease_activity = interpret_mayo_score(total_score)

        result = {
            "patient_id": patient_id,
            "stool_frequency_score": stool_score,
            "stool_frequency_reasoning": stool_reasoning,
            "rectal_bleeding_score": bleeding_score,
            "rectal_bleeding_reasoning": bleeding_reasoning,
            "endoscopic_score": endo_val,
            "endoscopic_reasoning": endo_reasoning,
            "physician_global_score": pga_score,
            "physician_global_reasoning": pga_reasoning,
            "total_mayo_score": total_score,
            "disease_activity": disease_activity
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Mayo Score/DAI for Ulcerative Colitis Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    result = asyncio.run(calculate_mayo_score(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
