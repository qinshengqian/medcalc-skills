#!/usr/bin/env python3
"""
Crohn's Disease Activity Index (CDAI) Calculator

Calculates the CDAI score for a given patient based on EHR data.
Uses the official CDAI formula from Best et al. (1976).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


def extract_rows(result):
    """Extract rows from MCP manager SQL query result.
    
    The manager.execute() result can come in various formats:
    - A list of dicts with 'sql_id' and 'result' keys
    - A string representation of such a list
    - A list of row dicts directly
    - A dict with nested content
    """
    if result is None:
        return []
    
    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    
    # If it's a list
    if isinstance(result, list):
        if len(result) == 0:
            return []
        # Check if it's a list with sql_id/result structure
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            # Format: [{"sql_id": 0, "result": [...]}]
            all_rows = []
            for item in result:
                if isinstance(item, dict) and "result" in item:
                    rows = item["result"]
                    if isinstance(rows, list):
                        all_rows.extend(rows)
                    elif isinstance(rows, str):
                        try:
                            parsed = json.loads(rows)
                            if isinstance(parsed, list):
                                all_rows.extend(parsed)
                        except (json.JSONDecodeError, TypeError):
                            pass
            return all_rows
        else:
            # It's already a list of row dicts
            return result
    
    # If it's a dict
    if isinstance(result, dict):
        if "result" in result:
            return extract_rows(result["result"])
        # It might be a single row
        return [result]
    
    return []


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all required patient data from the EHR database."""

    # Query vital signs (weight, temperature, defecate_frequency)
    vital_signs_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT weight, temperature, defecate_frequency, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            ORDER BY measure_time DESC
            LIMIT 10
            """
        }
    )

    # Query laboratory results (hematocrit)
    lab_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
              AND (test_item_name ILIKE '%hematocrit%' OR test_item_name ILIKE '%Hct%')
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    # Query patient information (sex for hematocrit deviation)
    patient_info_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT gender, birth_date, patient_id
            FROM patient_information
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            """
        }
    )

    # Query examination report (medical history and exam findings)
    exam_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT medical_history, exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    # Query diagnostic records (extraintestinal complications)
    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Extract rows from each result
    vital_signs = extract_rows(vital_signs_raw)
    lab_results = extract_rows(lab_raw)
    patient_info_rows = extract_rows(patient_info_raw)
    exam_reports = extract_rows(exam_raw)
    diag_records = extract_rows(diag_raw)

    # Patient info: take first row if available
    patient_info = patient_info_rows[0] if patient_info_rows else {}

    return {
        "vital_signs": vital_signs,
        "laboratory_result": lab_results,
        "patient_information": patient_info,
        "examination_report": exam_reports,
        "diagnostic_record": diag_records,
    }


def compute_cdai(parsed: dict) -> dict:
    """
    Compute CDAI score from parsed patient data.

    CDAI = 2*X1 + 5*X2 + 7*X3 + 20*X4 + 30*X5 + 10*X6 + 6*X7 + 6.5*X8

    Where:
        X1 = Total number of liquid/soft stools in past 7 days
        X2 = Average daily abdominal pain rating (0-3)
        X3 = Average daily general well-being rating (0-4)
        X4 = Number of extraintestinal complications
        X5 = Abdominal mass (0=no, 2=questionable, 5=definite)
        X6 = Hematocrit deviation from standard (47 - Hct for males, 42 - Hct for females; only if positive)
        X7 = Weight deviation percentage (100 * (1 - current_weight/standard_weight); only if positive)
        X8 = Anti-diarrhea drug use (0=no, 1=yes)
    """

    vital_signs = parsed.get("vital_signs", [])
    lab_results = parsed.get("laboratory_result", [])
    patient_info = parsed.get("patient_information", {})
    exam_reports = parsed.get("examination_report", [])
    diag_records = parsed.get("diagnostic_record", [])

    # --- X1: Total number of liquid/soft stools in past 7 days ---
    # From vital_signs defecate_frequency or exam history
    x1 = 0
    if vital_signs:
        defecate = vital_signs[0].get("defecate_frequency", "")
        if defecate and "per day" in str(defecate).lower():
            try:
                daily_avg = float(str(defecate).split()[0])
                x1 = int(daily_avg * 7)
            except (ValueError, IndexError):
                x1 = 0

    # Override from exam history if available (more specific)
    if exam_reports:
        history = exam_reports[0].get("medical_history", "")
        if history and "stools" in str(history).lower():
            # Try to extract daily average from history text
            match = re.search(r'(\d+)\s*(?:per day|/day|/d)', str(history).lower())
            if match:
                daily_avg = int(match.group(1))
                x1 = daily_avg * 7

    # --- X2: Average daily abdominal pain rating (0-3) ---
    # Derived from clinical description
    x2 = 0
    if exam_reports:
        history = str(exam_reports[0].get("medical_history", "")).lower()
        findings = str(exam_reports[0].get("exam_findings", "")).lower()
        combined = history + " " + findings
        if "severe" in combined and "moderate" in combined:
            x2 = 2.5  # moderate to severe
        elif "severe" in combined:
            x2 = 3.0
        elif "moderate" in combined:
            x2 = 2.0
        elif "mild" in combined:
            x2 = 1.0

    # --- X3: Average daily general well-being rating (0-4) ---
    x3 = 0
    if exam_reports:
        history = str(exam_reports[0].get("medical_history", "")).lower()
        if "terrible" in history:
            x3 = 4.0
        elif "very poor" in history:
            x3 = 3.0
        elif "below baseline" in history or "below par" in history or "poor" in history:
            x3 = 2.0
        elif "slightly" in history:
            x3 = 1.0

    # --- X4: Number of extraintestinal complications ---
    # Check for: arthritis/arthralgias, iritis/uveitis, EN/PG/aphthous stomatitis,
    #            anal fissure/fistula/abscess, other fistula, fever >37.8C
    x4 = 0
    has_arthralgia = False
    has_iritis = False
    has_skin_oral = False
    has_anal_fissure_fistula = False
    has_other_fistula = False
    has_fever = False

    # Check diagnostic records
    for diag in diag_records:
        diag_name = str(diag.get("diagnosis_name", "")).lower()
        if "arthralgia" in diag_name or "arthritis" in diag_name:
            has_arthralgia = True
        if "iritis" in diag_name or "uveitis" in diag_name:
            has_iritis = True
        if "fistula" in diag_name and "anal" not in diag_name:
            has_other_fistula = True
        if "fissure" in diag_name or ("fistula" in diag_name and "anal" in diag_name) or "abscess" in diag_name:
            has_anal_fissure_fistula = True

    # Helper: check if a term appears in a non-negated context
    def is_present(text, positive_terms, negative_terms=None):
        """Check if any positive term appears without being negated."""
        if negative_terms is None:
            negative_terms = []
        text_lower = text.lower()
        for neg in negative_terms:
            if neg in text_lower:
                return False
        for pos in positive_terms:
            if pos in text_lower:
                # Check if it's negated in the immediate context
                idx = text_lower.index(pos)
                # Look at 15 characters before the match for negation words
                prefix = text_lower[max(0, idx-15):idx]
                if any(neg_word in prefix for neg_word in ["no ", "no ", "without", "denies", "denied", "negative for", "absent", "not "]):
                    return False
                return True
        return False

    # Check exam findings with proper negation handling
    if exam_reports:
        findings = str(exam_reports[0].get("exam_findings", "")).lower()
        history = str(exam_reports[0].get("medical_history", "")).lower()
        combined = findings + " " + history

        # Arthralgia/arthritis - patient has joint pain
        if is_present(combined, ["arthritis", "arthralgia", "joint pain", "joint tenderness"]):
            has_arthralgia = True
        # But also check for explicit negation like "no joint pain"
        if "no joint pain" in combined or "no arthritis" in combined or "no arthralgia" in combined:
            has_arthralgia = False

        # Iritis/uveitis
        has_iritis = is_present(combined, ["iritis", "uveitis"])
        # scleral injection can indicate uveitis, but "no scleral injection" is negative
        if "no scleral injection" in combined:
            has_iritis = False
        elif "scleral injection" in combined:
            has_iritis = True

        # Skin/oral: erythema nodosum, pyoderma gangrenosum, aphthous stomatitis
        has_skin_oral = is_present(combined, ["erythema nodosum", "pyoderma gangrenosum"])
        # aphthous stomatitis - check for negation
        if "aphthous" in combined:
            if "no aphthous" in combined or "without aphthous" in combined:
                has_skin_oral = False
            else:
                has_skin_oral = True

        # Anal fissure/fistula/abscess
        has_anal_fissure_fistula = False
        # Check for positive mentions first
        for term in ["anal fissure", "perianal fistula", "anal fistula", "perianal abscess", "anal abscess"]:
            if term in combined:
                # Check if negated
                idx = combined.index(term)
                prefix = combined[max(0, idx-15):idx]
                if not any(neg_word in prefix for neg_word in ["no ", "without", "denies", "denied", "negative for", "absent", "not "]):
                    has_anal_fissure_fistula = True
        # Explicit negative statements override
        if "no fissure" in combined or "no active fissure" in combined:
            if "no fistula" in combined or "no abscess" in combined:
                has_anal_fissure_fistula = False
        # Also handle "skin tags only" pattern (not a complication)
        if "skin tags only" in combined and has_anal_fissure_fistula:
            has_anal_fissure_fistula = False

    # Check temperature for fever
    if vital_signs:
        temp_str = vital_signs[0].get("temperature", "")
        try:
            temp = float(temp_str)
            if temp > 37.8:
                has_fever = True
        except (ValueError, TypeError):
            pass

    # Also check history for fever
    if exam_reports:
        history = str(exam_reports[0].get("medical_history", "")).lower()
        if "fever" in history and "denies fever" not in history and "no fever" not in history:
            has_fever = True
        elif "denies fever" in history or "no fever" in history:
            has_fever = False

    x4 = sum([has_arthralgia, has_iritis, has_skin_oral, has_anal_fissure_fistula, has_other_fistula, has_fever])

    # --- X5: Abdominal mass (0=no, 2=questionable, 5=definite) ---
    x5 = 0
    if exam_reports:
        findings = str(exam_reports[0].get("exam_findings", "")).lower()
        if "definite" in findings and "mass" in findings:
            x5 = 5
        elif "questionable" in findings and "mass" in findings:
            x5 = 2
        elif "no palpable mass" in findings or "no mass" in findings:
            x5 = 0

    # --- X6: Hematocrit deviation ---
    # Males: 47 - Hct; Females: 42 - Hct; only if positive
    x6 = 0
    hematocrit = None
    for lab in lab_results:
        if "hematocrit" in str(lab.get("test_item_name", "")).lower():
            try:
                hematocrit = float(lab.get("test_result", 0))
            except (ValueError, TypeError):
                pass
            break

    if hematocrit is not None:
        sex = str(patient_info.get("gender", "")).lower()
        if "male" in sex and "female" not in sex:
            standard_hct = 47
        else:
            standard_hct = 42
        deviation = standard_hct - hematocrit
        x6 = max(0, deviation)

    # --- X7: Weight deviation percentage ---
    # 100 * (1 - current_weight / standard_weight); only if positive
    # Standard weight approximation: if no prior weight available, assume current weight is standard
    x7 = 0
    current_weight_kg = None
    if vital_signs:
        weight_str = vital_signs[0].get("weight", "")
        try:
            current_weight_kg = float(weight_str)
        except (ValueError, TypeError):
            pass

    if current_weight_kg:
        # Check exam history for weight loss percentage
        if exam_reports:
            history = str(exam_reports[0].get("medical_history", "")).lower()
            # Look for weight loss patterns like "1-9%" or "5%"
            match = re.search(r'(\d+)\s*[-–]\s*(\d+)\s*%', history)
            if match:
                avg_loss_pct = (int(match.group(1)) + int(match.group(2))) / 2
                x7 = avg_loss_pct
            else:
                match = re.search(r'(\d+)\s*%\s*weight\s*loss', history)
                if match:
                    x7 = float(match.group(1))

    # --- X8: Anti-diarrhea drug use (0=no, 1=yes) ---
    x8 = 0
    if exam_reports:
        history = str(exam_reports[0].get("medical_history", "")).lower()
        if "anti-diarrheal" in history or "antidiarrheal" in history or "loperamide" in history:
            x8 = 1

    # --- Calculate CDAI ---
    cdai_score = (
        2 * x1 +
        5 * x2 +
        7 * x3 +
        20 * x4 +
        30 * x5 +
        10 * x6 +
        6 * x7 +
        6.5 * x8
    )

    cdai_score = round(cdai_score, 1)

    # --- Determine severity ---
    if cdai_score < 150:
        severity = "Remission (clinical quiescence)"
    elif cdai_score <= 219:
        severity = "Mildly active disease"
    elif cdai_score <= 450:
        severity = "Moderately active disease"
    else:
        severity = "Severely active disease"

    return {
        "cdai_score": cdai_score,
        "severity": severity,
        "components": {
            "X1_stools_7days": x1,
            "X2_abdominal_pain": x2,
            "X3_well_being": x3,
            "X4_extraintestinal_complications": x4,
            "X5_abdominal_mass": x5,
            "X6_hematocrit_deviation": x6,
            "X7_weight_deviation_pct": x7,
            "X8_anti_diarrhea_drug": x8
        }
    }


async def main(patient_id: str):
    """Main function to calculate CDAI for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch and parse patient data from EHR
        parsed = await fetch_patient_data(manager, patient_id)

        # Compute CDAI
        result = compute_cdai(parsed)

        # Output the result
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Crohn's Disease Activity Index (CDAI) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
