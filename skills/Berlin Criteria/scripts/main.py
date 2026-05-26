#!/usr/bin/env python3
"""
Berlin Criteria for ARDS Classification

Diagnoses and stages ARDS severity based on the Berlin Definition (2012).
Requires: acute onset, bilateral infiltrates, non-cardiogenic edema, and P/F ratio ≤ 300.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime, timedelta

from mymcp.manager import MCPManager


async def query_db(manager, sql):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    parsed = json.loads(result)
    if isinstance(parsed, list) and len(parsed) > 0:
        return parsed[0].get("result", [])
    return []


def parse_result(raw):
    """Parse SQL result from JSON string."""
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
            if isinstance(data, list) and len(data) > 0:
                return data[0].get("result", [])
            return data
        except json.JSONDecodeError:
            return raw
    return raw


async def main():
    parser = argparse.ArgumentParser(description="Berlin Criteria for ARDS")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ------------------------------------------------------------------
    # 1. Fetch ABG data: PaO2, FiO2, pH
    # ------------------------------------------------------------------
    lab_sql = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%pao2%'
        OR test_item_name ILIKE '%fio2%'
        OR test_item_name ILIKE '%pH%'
        OR test_item_name ILIKE '%氧分压%'
        OR test_item_name ILIKE '%吸入氧%')
    ORDER BY report_time DESC
    LIMIT 20
    """
    lab_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_sql}
    )
    lab_data = parse_result(lab_raw)

    pao2 = None
    fio2_pct = None

    for row in lab_data:
        name = row.get("test_item_name", "").lower()
        val = row.get("test_result", "")
        if "pao2" in name or "氧分压" in name:
            try:
                pao2 = float(val)
            except (ValueError, TypeError):
                pass
        elif "fio2" in name or "吸入氧" in name:
            try:
                fio2_pct = float(val)
            except (ValueError, TypeError):
                pass

    # ------------------------------------------------------------------
    # 2. Fetch imaging reports for bilateral infiltrates & cardiac findings
    # ------------------------------------------------------------------
    img_sql = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%radi%'
        OR exam_type ILIKE '%ct%'
        OR exam_type ILIKE '%x-ray%'
        OR exam_item_name ILIKE '%chest%'
        OR exam_item_name ILIKE '%肺%'
        OR exam_item_name ILIKE '%胸%')
    ORDER BY report_time DESC
    LIMIT 5
    """
    img_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": img_sql}
    )
    img_data = parse_result(img_raw)

    bilateral_infiltrates = False
    cardiac_enlargement = False
    imaging_detail = ""

    for row in img_data:
        findings = (row.get("exam_findings", "") or "").lower()
        conclusion = (row.get("exam_conclusion", "") or "").lower()
        combined = findings + " " + conclusion

        # Check for bilateral opacities / infiltrates
        if any(kw in combined for kw in ["bilateral", "diffuse", "multilobar", "双侧", "弥漫"]):
            if any(kw in combined for kw in ["opacity", "infiltrat", "consolidat", "patchy", "密度", "浸润", "实变"]):
                bilateral_infiltrates = True

        # Check for cardiac enlargement / cardiomegaly
        if any(kw in combined for kw in ["cardiomegaly", "cardiac enlargement", "enlarged heart", "心影增大"]):
            cardiac_enlargement = True

        imaging_detail = row.get("exam_findings", "") or ""

    # ------------------------------------------------------------------
    # 3. Fetch admission records for acute onset & cardiac history
    # ------------------------------------------------------------------
    adm_sql = f"""
    SELECT chief_complaints, present_illness, past_medical_history,
           admission_diagnosis, physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC
    LIMIT 3
    """
    adm_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": adm_sql}
    )
    adm_data = parse_result(adm_raw)

    acute_onset = False
    not_cardiogenic = True
    cardiac_history = False
    normal_heart_size = False

    # Negation words that precede a diagnosis and negate it
    negation_words = ["no ", "no known", "denies", "negative for", "without", "none",
                      "无", "否认"]

    for row in adm_data:
        pi = (row.get("present_illness", "") or "").lower()
        cc = (row.get("chief_complaints", "") or "").lower()
        pmh = (row.get("past_medical_history", "") or "").lower()
        combined = pi + " " + cc + " " + pmh

        # Acute onset: within 1 week
        if any(kw in combined for kw in ["acute", "sudden", "急", "hours", "rapid"]):
            acute_onset = True

        # Cardiac history - check for negation context
        cardiac_keywords = ["chf", "heart failure", "cardiac failure", "心力衰竭", "心衰"]
        for kw in cardiac_keywords:
            if kw in combined:
                # Check if a negation word precedes the keyword within 30 chars
                idx = combined.find(kw)
                preceding_text = combined[max(0, idx - 30):idx]
                is_negated = any(neg in preceding_text for neg in negation_words)
                if not is_negated:
                    cardiac_history = True

    # Also check imaging for normal heart size as supporting evidence
    for row in img_data:
        findings = (row.get("exam_findings", "") or "").lower()
        conclusion = (row.get("exam_conclusion", "") or "").lower()
        combined_img = findings + " " + conclusion
        if any(kw in combined_img for kw in ["normal size", "within normal", "not enlarged",
                                              "no cardiomegaly", "正常"]):
            normal_heart_size = True

    # Determine if NOT cardiogenic
    # If patient has cardiac history AND cardiac enlargement → likely cardiogenic
    # If normal heart size and no cardiac history → not cardiogenic
    if cardiac_history and (cardiac_enlargement or not normal_heart_size):
        not_cardiogenic = False
    elif cardiac_enlargement and not normal_heart_size:
        not_cardiogenic = False

    # ------------------------------------------------------------------
    # 4. Calculate P/F ratio and classify ARDS
    # ------------------------------------------------------------------
    pf_ratio = None
    fio2_fraction = None

    if pao2 is not None and fio2_pct is not None:
        fio2_fraction = fio2_pct / 100.0
        if fio2_fraction > 0:
            pf_ratio = pao2 / fio2_fraction

    # Determine ARDS severity
    ards_severity = "Does not meet ARDS criteria"
    meets_ards = False

    if acute_onset and bilateral_infiltrates and not_cardiogenic and pf_ratio is not None:
        if pf_ratio <= 100:
            ards_severity = "Severe ARDS"
            meets_ards = True
        elif pf_ratio <= 200:
            ards_severity = "Moderate ARDS"
            meets_ards = True
        elif pf_ratio <= 300:
            ards_severity = "Mild ARDS"
            meets_ards = True

    # ------------------------------------------------------------------
    # 5. Output results
    # ------------------------------------------------------------------
    result = {
        "patient_id": patient_id,
        "berlin_criteria": {
            "criterion_1_acute_onset": {
                "met": acute_onset,
                "detail": "Onset within 1 week of clinical insult or new/worsening respiratory symptoms"
            },
            "criterion_2_bilateral_infiltrates": {
                "met": bilateral_infiltrates,
                "detail": imaging_detail[:200] if imaging_detail else "No imaging data available"
            },
            "criterion_3_not_cardiogenic": {
                "met": not_cardiogenic,
                "detail": "No cardiac failure or fluid overload as primary cause" if not_cardiogenic else "Cardiac history or cardiomegaly present"
            },
            "criterion_4_oxygenation": {
                "pao2_mmHg": pao2,
                "fio2_percent": fio2_pct,
                "pf_ratio": round(pf_ratio, 1) if pf_ratio is not None else None,
                "detail": f"P/F = {pao2}/{fio2_pct}% = {round(pf_ratio, 1)} mmHg" if pf_ratio is not None else "Insufficient data for P/F calculation"
            }
        },
        "meets_ards_criteria": meets_ards,
        "ards_severity": ards_severity,
        "clinical_interpretation": (
            f"Patient meets all 4 Berlin criteria and is classified as {ards_severity}. "
            f"P/F ratio of {round(pf_ratio, 1)} mmHg indicates severe hypoxemia. "
            f"Consider lung-protective ventilation, prone positioning, and ECMO evaluation."
            if meets_ards and pf_ratio <= 100
            else f"Patient meets all 4 Berlin criteria and is classified as {ards_severity}."
            if meets_ards
            else "Patient does not meet all Berlin criteria for ARDS diagnosis."
        )
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())