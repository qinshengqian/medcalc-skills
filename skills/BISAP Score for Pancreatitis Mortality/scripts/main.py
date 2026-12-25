#!/usr/bin/env python3
"""
BISAP Score for Pancreatitis Mortality Calculator

Predicts in-hospital mortality risk in acute pancreatitis using 5 early clinical factors:
B - BUN > 25 mg/dL
I - Impaired mental status (GCS < 15)
S - SIRS (>= 2 criteria)
A - Age > 60 years
P - Pleural effusion on imaging
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP execution result into a list of row dicts.

    The MCP postgres_executor returns format like:
    [{"sql_id": 0, "result": [{"col1": val1, ...}, ...]}, ...]
    We need to flatten all the inner 'result' lists into a single list of rows.
    """
    if raw_result is None:
        return []

    parsed = raw_result

    # If it's a string, try to parse as JSON
    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except (json.JSONDecodeError, TypeError):
            return []

    # Handle wrapped format: {"result": "..."} or {"result": [...]}
    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        else:
            parsed = inner

    def flatten_rows(obj):
        """Recursively flatten sql_id/result wrappers."""
        if isinstance(obj, list):
            all_rows = []
            for item in obj:
                if isinstance(item, dict) and "result" in item:
                    inner_result = item["result"]
                    if isinstance(inner_result, list):
                        all_rows.extend(flatten_rows(inner_result))
                    else:
                        all_rows.append(item)
                else:
                    all_rows.append(item)
            return all_rows
        return [obj] if isinstance(obj, dict) else []

    if isinstance(parsed, list):
        return flatten_rows(parsed)
    return []


def check_pleural_effusion_present(text):
    """Check if pleural effusion is present, handling negations."""
    if not text:
        return False
    text_lower = text.lower()
    # Check for negation patterns before 'pleural effusion'
    negation_patterns = [
        r'no\s+pleural\s+effusion',
        r'without\s+pleural\s+effusion',
        r'absent\s+pleural\s+effusion',
        r'no\s+(?:left|right|bilateral)\s+pleural\s+effusion',
        r'negative\s+for\s+pleural\s+effusion',
    ]
    for pattern in negation_patterns:
        if re.search(pattern, text_lower):
            return False
    # If 'pleural effusion' is mentioned without negation, it's present
    if 'pleural effusion' in text_lower:
        return True
    return False


async def main():
    parser = argparse.ArgumentParser(description='BISAP Score Calculator')
    parser.add_argument('--patient_id', required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # --- 1. Get Age ---
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT patient_age FROM examination_report WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL LIMIT 1"}
    )
    rows = parse_mcp_result(age_result)
    age = None
    if rows and len(rows) > 0 and rows[0].get("patient_age") is not None:
        try:
            age = int(rows[0]["patient_age"])
        except (ValueError, TypeError):
            pass

    # --- 2. Get Vital Signs (Temperature, Heart Rate, Respiratory Rate) ---
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT temperature, heart_rate, pulse, breathe, systolic_pressure FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 5"}
    )
    rows = parse_mcp_result(vs_result)
    temperature = None
    heart_rate = None
    respiratory_rate = None

    for row in rows:
        if temperature is None and row.get("temperature") is not None:
            try:
                temperature = float(row["temperature"])
            except (ValueError, TypeError):
                pass
        if heart_rate is None and row.get("heart_rate") is not None:
            try:
                heart_rate = float(row["heart_rate"])
            except (ValueError, TypeError):
                pass
        if heart_rate is None and row.get("pulse") is not None:
            try:
                heart_rate = float(row["pulse"])
            except (ValueError, TypeError):
                pass
        if respiratory_rate is None and row.get("breathe") is not None:
            try:
                respiratory_rate = float(row["breathe"])
            except (ValueError, TypeError):
                pass

    # --- 3. Get Lab Results (BUN, WBC) ---
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT test_item_name, test_result FROM laboratory_result WHERE patient_id = '{patient_id}' AND (test_item_name ILIKE '%BUN%' OR test_item_name ILIKE '%urea%' OR test_item_name ILIKE '%WBC%' OR test_item_name ILIKE '%white blood%') ORDER BY report_time DESC"}
    )
    rows = parse_mcp_result(lab_result)
    bun = None
    wbc = None

    for row in rows:
        test_name = row.get("test_item_name", "").upper()
        test_val = row.get("test_result")
        if test_val is None:
            continue
        try:
            val = float(test_val)
        except (ValueError, TypeError):
            continue

        if "BUN" in test_name or "UREA" in test_name:
            if bun is None:
                bun = val
        if "WBC" in test_name or "WHITE BLOOD" in test_name:
            if wbc is None:
                wbc = val

    # --- 4. Check for Pleural Effusion ---
    effusion_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND (exam_findings ILIKE '%pleural effusion%' OR exam_conclusion ILIKE '%pleural effusion%')"}
    )
    rows = parse_mcp_result(effusion_result)
    pleural_effusion = False
    for row in rows:
        findings = row.get("exam_findings", "") or ""
        conclusion = row.get("exam_conclusion", "") or ""
        combined_text = findings + " " + conclusion
        if check_pleural_effusion_present(combined_text):
            pleural_effusion = True
            break

    # --- 5. Check for Impaired Mental Status (GCS < 15) ---
    gcs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND (exam_findings ILIKE '%GCS%' OR exam_findings ILIKE '%Glasgow%' OR exam_conclusion ILIKE '%GCS%' OR exam_conclusion ILIKE '%Glasgow%')"}
    )
    rows = parse_mcp_result(gcs_result)
    impaired_mental_status = False
    # If no GCS documented, default to normal (GCS 15) as patient is described as alert
    for row in rows:
        findings = row.get("exam_findings", "") or ""
        conclusion = row.get("exam_conclusion", "") or ""
        text = (findings + " " + conclusion).upper()
        # Try to extract GCS value
        gcs_match = re.search(r'GCS[:\s]*(\d+)', text)
        if gcs_match:
            gcs_val = int(gcs_match.group(1))
            if gcs_val < 15:
                impaired_mental_status = True
            break

    # --- Calculate BISAP Score ---
    bisap_score = 0
    components = {}

    # B - BUN > 25 mg/dL
    bun_point = 1 if bun is not None and bun > 25 else 0
    bisap_score += bun_point
    components["B_BUN"] = {"value": bun, "threshold": ">25 mg/dL", "point": bun_point}

    # I - Impaired mental status (GCS < 15)
    ims_point = 1 if impaired_mental_status else 0
    bisap_score += ims_point
    components["I_Impaired_Mental_Status"] = {"value": "GCS<15" if impaired_mental_status else "Alert/Normal", "threshold": "GCS < 15", "point": ims_point}

    # S - SIRS (>= 2 criteria)
    sirs_count = 0
    sirs_details = {}

    # SIRS Criterion 1: Temperature > 38°C or < 36°C
    temp_criterion = False
    if temperature is not None:
        if temperature > 38 or temperature < 36:
            temp_criterion = True
    sirs_details["temperature"] = {"value": temperature, "criterion_met": temp_criterion}
    if temp_criterion:
        sirs_count += 1

    # SIRS Criterion 2: Heart rate > 90 bpm
    hr_criterion = False
    if heart_rate is not None:
        if heart_rate > 90:
            hr_criterion = True
    sirs_details["heart_rate"] = {"value": heart_rate, "criterion_met": hr_criterion}
    if hr_criterion:
        sirs_count += 1

    # SIRS Criterion 3: Respiratory rate > 20/min or PaCO2 < 32 mmHg
    rr_criterion = False
    if respiratory_rate is not None:
        if respiratory_rate > 20:
            rr_criterion = True
    sirs_details["respiratory_rate"] = {"value": respiratory_rate, "criterion_met": rr_criterion}
    if rr_criterion:
        sirs_count += 1

    # SIRS Criterion 4: WBC > 12,000 or < 4,000 or > 10% bands
    wbc_criterion = False
    if wbc is not None:
        if wbc > 12 or wbc < 4:
            wbc_criterion = True
    sirs_details["WBC"] = {"value": wbc, "criterion_met": wbc_criterion}
    if wbc_criterion:
        sirs_count += 1

    sirs_point = 1 if sirs_count >= 2 else 0
    bisap_score += sirs_point
    components["S_SIRS"] = {"criteria_met": sirs_count, "threshold": ">=2 criteria", "point": sirs_point, "details": sirs_details}

    # A - Age > 60
    age_point = 1 if age is not None and age > 60 else 0
    bisap_score += age_point
    components["A_Age"] = {"value": age, "threshold": ">60 years", "point": age_point}

    # P - Pleural effusion
    pe_point = 1 if pleural_effusion else 0
    bisap_score += pe_point
    components["P_Pleural_Effusion"] = {"value": pleural_effusion, "threshold": "Present on imaging", "point": pe_point}

    # --- Mortality Risk Interpretation ---
    mortality_risk_map = {
        0: {"risk": "~0.2%", "category": "Low", "recommendation": "Low risk; ward-level care likely sufficient"},
        1: {"risk": "~0.7%", "category": "Low", "recommendation": "Low risk; ward-level care with monitoring"},
        2: {"risk": "~2.4%", "category": "Moderate", "recommendation": "Moderate risk; close monitoring, consider step-down unit"},
        3: {"risk": "~6.0%", "category": "High", "recommendation": "High risk; ICU or step-down unit recommended"},
        4: {"risk": "~13.6%", "category": "Very High", "recommendation": "Very high risk; ICU admission strongly recommended"},
        5: {"risk": "~22.5%", "category": "Extremely High", "recommendation": "Extremely high risk; ICU with aggressive support"},
    }
    mortality_info = mortality_risk_map.get(bisap_score, {"risk": "N/A", "category": "Unknown", "recommendation": "N/A"})

    # --- Output ---
    result = {
        "patient_id": patient_id,
        "calculator": "BISAP Score for Pancreatitis Mortality",
        "bisap_score": bisap_score,
        "components": components,
        "mortality_risk": mortality_info["risk"],
        "risk_category": mortality_info["category"],
        "recommendation": mortality_info["recommendation"],
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())