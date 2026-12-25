#!/usr/bin/env python3
"""
Montreal Classification for Inflammatory Bowel Disease (IBD)

Classifies IBD (Crohn's Disease and Ulcerative Colitis) by disease type,
extent, and severity using the Montreal classification system.

References:
- Silverberg MS, et al. Gut. 2005;54(suppl_1):ii1-ii31.
- Satsangi J, et al. Gut. 2006;55(6):749-753.
"""

import os
import sys
import json
import re
import argparse
import asyncio

# Add skills root to path for MCPManager
sys.path.insert(0, os.environ.get("SKILLS_ROOT_PATH", "."))

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool result into a list of row dicts.

    The MCP postgres_executor returns a JSON string like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}, ...]}]

    We need to extract the rows from the nested "result" key.
    """
    if result is None:
        return []

    # If it's a string, parse as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    elif isinstance(result, list):
        parsed = result
    elif isinstance(result, dict):
        parsed = [result]
    elif hasattr(result, 'content'):
        # MCP CallToolResult object
        text_parts = []
        for content_item in result.content:
            if hasattr(content_item, 'text'):
                text_parts.append(content_item.text)
            elif isinstance(content_item, str):
                text_parts.append(content_item)
        combined_text = " ".join(text_parts)
        try:
            parsed = json.loads(combined_text)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        try:
            parsed = json.loads(str(result))
        except (json.JSONDecodeError, TypeError):
            return []

    # Extract rows from the [{sql_id, result: [rows]}] structure
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            elif isinstance(rows, str):
                try:
                    return json.loads(rows)
                except (json.JSONDecodeError, TypeError):
                    return []
        # Already a list of row dicts
        return parsed
    elif isinstance(parsed, dict) and "result" in parsed:
        rows = parsed["result"]
        if isinstance(rows, list):
            return rows
        elif isinstance(rows, str):
            try:
                return json.loads(rows)
            except (json.JSONDecodeError, TypeError):
                return []

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {"patient_id": patient_id}

    # 1. Get patient demographics
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}' AND is_valid = true;"
        }
    )
    demographics = parse_mcp_result(result)
    if demographics:
        row = demographics[0] if isinstance(demographics, list) else demographics
        data["gender"] = row.get("gender")
        data["birth_date"] = row.get("birth_date")

    # 2. Get diagnostic records for IBD type and extent
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name, main_flag, diagnosis_class_name, diagnosis_time FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY diagnosis_time DESC;"
        }
    )
    data["diagnoses"] = parse_mcp_result(result)

    # 3. Get admission record for clinical details
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT past_medical_history, admission_diagnosis, initial_diagnosis, present_illness, accessory_examination FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY create_time DESC LIMIT 1;"
        }
    )
    admission = parse_mcp_result(result)
    data["admission"] = admission[0] if admission else {}

    # 4. Get vital signs
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT heart_rate, pulse, temperature, defecate_frequency, weight, measure_time FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY measure_time DESC LIMIT 10;"
        }
    )
    data["vitals"] = parse_mcp_result(result)

    # 5. Get laboratory results
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (test_item_name ILIKE '%hemoglobin%' OR test_item_name ILIKE '%Hb%'
                 OR test_item_name ILIKE '%HGB%' OR test_item_name ILIKE '%CRP%'
                 OR test_item_name ILIKE '%C-reactive%' OR test_item_name ILIKE '%ESR%'
                 OR test_item_name ILIKE '%erythrocyte sedimentation%'
                 OR test_item_name ILIKE '%albumin%')
            ORDER BY report_time DESC LIMIT 20;"""
        }
    )
    data["labs"] = parse_mcp_result(result)

    # 6. Get examination reports (endoscopy/colonoscopy)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion, exam_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY exam_time DESC LIMIT 10;"""
        }
    )
    data["exams"] = parse_mcp_result(result)

    await manager.cleanup()
    return data


def classify_montreal(data: dict) -> dict:
    """Apply Montreal Classification logic to patient data."""

    result = {
        "patient_id": data["patient_id"],
        "ibd_type": None,
        "age_classification": None,
        "extent_classification": None,
        "severity_classification": None,
        "full_montreal_classification": None,
        "classification_details": {}
    }

    # ---- Step 1: Determine IBD Type ----
    ibd_type = None
    is_uc = False
    is_cd = False

    all_diagnosis_text = ""
    for diag in data.get("diagnoses", []):
        all_diagnosis_text += " " + (diag.get("diagnosis_name", "") or "").lower()

    admission = data.get("admission", {})
    all_diagnosis_text += " " + (admission.get("past_medical_history", "") or "").lower()
    all_diagnosis_text += " " + (admission.get("admission_diagnosis", "") or "").lower()
    all_diagnosis_text += " " + (admission.get("initial_diagnosis", "") or "").lower()
    all_diagnosis_text += " " + (admission.get("present_illness", "") or "").lower()

    if "ulcerative colitis" in all_diagnosis_text or "pancolitis" in all_diagnosis_text:
        is_uc = True
    if "crohn" in all_diagnosis_text:
        is_cd = True

    if is_uc and is_cd:
        ibd_type = "IBD-U (Indeterminate)"
    elif is_uc:
        ibd_type = "Ulcerative Colitis"
    elif is_cd:
        ibd_type = "Crohn's Disease"
    else:
        ibd_type = "Unknown"

    result["ibd_type"] = ibd_type

    # ---- Step 2: Parse lab values ----
    hb = None
    esr = None
    crp = None
    albumin = None

    for lab in data.get("labs", []):
        item = (lab.get("test_item_name", "") or "").lower()
        val_str = lab.get("test_result")
        if val_str is None:
            continue
        try:
            val = float(val_str)
        except (ValueError, TypeError):
            continue

        if "hemoglobin" in item or item in ["hb", "hgb"]:
            if hb is None:
                hb = val
        elif "sedimentation" in item or "esr" in item:
            if esr is None:
                esr = val
        elif "c-reactive" in item or "crp" in item:
            if crp is None:
                crp = val
        elif "albumin" in item:
            if albumin is None:
                albumin = val

    result["classification_details"]["hemoglobin_g_dL"] = hb
    result["classification_details"]["esr_mm_hr"] = esr
    result["classification_details"]["crp_mg_L"] = crp
    result["classification_details"]["albumin_g_dL"] = albumin

    # ---- Step 3: Parse vital signs ----
    heart_rate = None
    temperature = None
    stool_frequency = None

    for vs in data.get("vitals", []):
        if heart_rate is None:
            hr_str = vs.get("heart_rate") or vs.get("pulse")
            if hr_str:
                try:
                    heart_rate = float(hr_str)
                except (ValueError, TypeError):
                    pass

        if temperature is None:
            temp_str = vs.get("temperature")
            if temp_str:
                try:
                    temperature = float(temp_str)
                except (ValueError, TypeError):
                    pass

        if stool_frequency is None:
            sf = vs.get("defecate_frequency", "") or ""
            match = re.search(r'(\d+)', str(sf))
            if match:
                stool_frequency = int(match.group(1))

    result["classification_details"]["heart_rate_bpm"] = heart_rate
    result["classification_details"]["temperature_C"] = temperature
    result["classification_details"]["stool_frequency_per_day"] = stool_frequency
    result["classification_details"]["bloody_stools"] = "bloody" in all_diagnosis_text or "rectal bleeding" in all_diagnosis_text or "blood" in all_diagnosis_text

    # ---- Step 4: Determine extent ----
    all_clinical_text = all_diagnosis_text.lower()
    for exam in data.get("exams", []):
        all_clinical_text += " " + (exam.get("exam_findings", "") or "").lower()
        all_clinical_text += " " + (exam.get("exam_conclusion", "") or "").lower()
        all_clinical_text += " " + (exam.get("exam_site", "") or "").lower()

    if ibd_type == "Ulcerative Colitis" or ibd_type == "IBD-U (Indeterminate)":
        # UC Extent Classification
        if "pancolitis" in all_clinical_text or "extensive" in all_clinical_text or \
           ("splenic" in all_clinical_text and "proximal" in all_clinical_text) or \
           "entire colon" in all_clinical_text or "whole colon" in all_clinical_text or \
           "total colitis" in all_clinical_text:
            extent = "E3"
            extent_desc = "Extensive UC (pancolitis) — inflammation extends proximal to the splenic flexure"
        elif "left-sided" in all_clinical_text or "distal" in all_clinical_text or \
             "splenic flexure" in all_clinical_text or "sigmoid" in all_clinical_text or \
             "descending" in all_clinical_text:
            if "pancolitis" not in all_clinical_text and "extensive" not in all_clinical_text:
                extent = "E2"
                extent_desc = "Left-sided UC (distal UC) — inflammation distal to the splenic flexure"
            else:
                extent = "E3"
                extent_desc = "Extensive UC (pancolitis) — inflammation extends proximal to the splenic flexure"
        elif "proctitis" in all_clinical_text or "rectum" in all_clinical_text:
            if "pancolitis" not in all_clinical_text and "extensive" not in all_clinical_text:
                extent = "E1"
                extent_desc = "Ulcerative proctitis — inflammation limited to the rectum"
            else:
                extent = "E3"
                extent_desc = "Extensive UC (pancolitis) — inflammation extends proximal to the splenic flexure"
        else:
            extent = "Unknown"
            extent_desc = "Insufficient data to determine extent"

        result["extent_classification"] = extent
        result["classification_details"]["extent_description"] = extent_desc

        # ---- Step 5: Determine UC Severity ----
        s3_criteria = []
        if stool_frequency is not None and stool_frequency >= 6 and result["classification_details"]["bloody_stools"]:
            # S3: Severe UC — ≥6 bloody stools/day plus at least one systemic marker
            if heart_rate is not None and heart_rate > 90:
                s3_criteria.append(f"Pulse >90 bpm (recorded: {heart_rate})")
            if temperature is not None and temperature > 37.8:
                s3_criteria.append(f"Temperature >37.8°C (recorded: {temperature})")
            if hb is not None and hb < 10.5:
                s3_criteria.append(f"Hemoglobin <10.5 g/dL (recorded: {hb})")
            if esr is not None and esr > 30:
                s3_criteria.append(f"ESR >30 mm/hr (recorded: {esr})")

            if s3_criteria:
                severity = "S3"
                severity_desc = f"Severe UC — ≥6 bloody stools/day with {len(s3_criteria)} additional severity criteria: {'; '.join(s3_criteria)}"
            else:
                severity = "S2"
                severity_desc = "Moderate UC — >4 stools/day with minimal signs of systemic illness"
        elif stool_frequency is not None and stool_frequency > 4:
            severity = "S2"
            severity_desc = "Moderate UC — >4 stools/day with minimal signs of systemic illness"
        elif stool_frequency is not None and stool_frequency <= 4:
            if (esr is not None and esr > 30) or (crp is not None and crp > 5):
                severity = "S2"
                severity_desc = "Moderate UC — elevated inflammatory markers"
            else:
                severity = "S1"
                severity_desc = "Mild UC — ≤4 stools/day, no systemic illness, normal inflammatory markers"
        else:
            if "severe" in all_clinical_text:
                severity = "S3"
                severity_desc = "Severe UC — inferred from clinical documentation"
            elif "moderate" in all_clinical_text:
                severity = "S2"
                severity_desc = "Moderate UC — inferred from clinical documentation"
            elif "mild" in all_clinical_text:
                severity = "S1"
                severity_desc = "Mild UC — inferred from clinical documentation"
            else:
                severity = "Unknown"
                severity_desc = "Insufficient data to determine severity"

        result["severity_classification"] = severity
        result["classification_details"]["severity_description"] = severity_desc
        result["classification_details"]["s3_criteria_met"] = s3_criteria

    elif ibd_type == "Crohn's Disease":
        # CD Age Classification
        age_at_diagnosis = None
        birth_date = data.get("birth_date")
        if birth_date:
            from datetime import datetime
            try:
                bd = datetime.strptime(birth_date, "%Y-%m-%d")
                earliest_diag_time = None
                for diag in data.get("diagnoses", []):
                    dt = diag.get("diagnosis_time")
                    if dt:
                        if earliest_diag_time is None or dt < earliest_diag_time:
                            earliest_diag_time = dt
                if earliest_diag_time:
                    diag_date = datetime.strptime(earliest_diag_time[:10], "%Y-%m-%d")
                    age_at_diagnosis = (diag_date - bd).days / 365.25
            except:
                pass

        if age_at_diagnosis is not None:
            if age_at_diagnosis < 16:
                age_class = "A1"
                age_desc = "Below 16 years at diagnosis"
            elif age_at_diagnosis <= 40:
                age_class = "A2"
                age_desc = "Between 17 and 40 years at diagnosis"
            else:
                age_class = "A3"
                age_desc = "Above 40 years at diagnosis"
        else:
            age_class = "A2"
            age_desc = "Age classification estimated (insufficient date data)"

        result["age_classification"] = age_class
        result["classification_details"]["age_description"] = age_desc

        # CD Location Classification
        if "ileocolonic" in all_clinical_text or ("ileum" in all_clinical_text and "colon" in all_clinical_text):
            location = "L3"
            loc_desc = "Ileocolonic"
        elif "terminal ileum" in all_clinical_text or "ileum" in all_clinical_text or "ileal" in all_clinical_text:
            location = "L1"
            loc_desc = "Terminal ileum"
        elif "colon" in all_clinical_text or "colonic" in all_clinical_text:
            location = "L2"
            loc_desc = "Colon"
        else:
            location = "Unknown"
            loc_desc = "Insufficient data to determine location"

        upper_gi = "upper gi" in all_clinical_text or "stomach" in all_clinical_text or \
                   "duodenum" in all_clinical_text or "jejunum" in all_clinical_text or \
                   "esophag" in all_clinical_text

        location_with_modifier = f"{location}+L4" if upper_gi and location != "Unknown" else location

        result["extent_classification"] = location_with_modifier
        result["classification_details"]["location_description"] = loc_desc + (" + Upper GI disease" if upper_gi else "")

        # CD Behavior Classification
        if "strictur" in all_clinical_text:
            behavior = "B2"
            beh_desc = "Stricturing"
        elif "penetrat" in all_clinical_text or "fistula" in all_clinical_text or "abscess" in all_clinical_text:
            behavior = "B3"
            beh_desc = "Penetrating"
        else:
            behavior = "B1"
            beh_desc = "Non-stricturing, non-penetrating"

        perianal = "perianal" in all_clinical_text or "anal fistula" in all_clinical_text or "anal fissure" in all_clinical_text
        behavior_with_modifier = f"{behavior}p" if perianal else behavior

        result["severity_classification"] = behavior_with_modifier
        result["classification_details"]["behavior_description"] = beh_desc + (" + Perianal disease" if perianal else "")

    # ---- Step 6: Compile Full Classification ----
    components = []
    if result["ibd_type"] in ["Ulcerative Colitis", "IBD-U (Indeterminate)"]:
        if result["extent_classification"] and result["extent_classification"] != "Unknown":
            components.append(result["extent_classification"])
        if result["severity_classification"] and result["severity_classification"] != "Unknown":
            components.append(result["severity_classification"])
        full_class = "UC " + " ".join(components) if components else "UC (incomplete classification)"
    elif result["ibd_type"] == "Crohn's Disease":
        if result.get("age_classification"):
            components.append(result["age_classification"])
        if result["extent_classification"] and "Unknown" not in result["extent_classification"]:
            components.append(result["extent_classification"])
        if result["severity_classification"] and "Unknown" not in result["severity_classification"]:
            components.append(result["severity_classification"])
        full_class = "CD " + " ".join(components) if components else "CD (incomplete classification)"
    else:
        full_class = "Unable to classify — insufficient IBD diagnosis data"

    result["full_montreal_classification"] = full_class

    return result


async def main_async():
    parser = argparse.ArgumentParser(description="Montreal Classification for IBD")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    # Step 1: Get patient data from EHR
    patient_data = await get_patient_data(args.patient_id)

    # Step 2: Apply Montreal Classification
    classification = classify_montreal(patient_data)

    # Step 3: Output results
    print(json.dumps(classification, indent=2, default=str))


def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
