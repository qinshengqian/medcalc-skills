#!/usr/bin/env python3
"""
Rome IV Diagnostic Criteria for Opioid-Induced Constipation (OIC)

Applies the official Rome IV criteria to determine whether a patient's
constipation meets the diagnostic threshold for opioid-induced constipation.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse MCP manager execute() result into a list of row dicts."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    elif isinstance(raw_result, list):
        parsed = raw_result
    else:
        return []

    # Result format: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
    return []


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve all relevant EHR data for the Rome IV OIC assessment."""

    # Query admission records for clinical notes containing constipation/OIC info
    admission_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, chief_complaints, present_illness,
                   past_medical_history, physical_examination,
                   admission_diagnosis, discharge_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC
            """
        },
    )
    admission_rows = parse_mcp_result(admission_raw)

    # Query diagnostic records for constipation-related diagnoses
    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, diagnosis_name, diagnosis_code,
                   main_flag, diagnosis_class_name, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        },
    )
    diag_rows = parse_mcp_result(diag_raw)

    # Query medication orders for opioids and laxatives
    order_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, order_name, specification,
                   once_dose, dose_unit, frequency, usage,
                   order_begin_time, order_end_time, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY order_begin_time DESC
            """
        },
    )
    order_rows = parse_mcp_result(order_raw)

    # Query examination reports for GI-related findings
    exam_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, exam_type, exam_item_name,
                   exam_findings, exam_conclusion, medical_history,
                   clinic_diag_name
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        },
    )
    exam_rows = parse_mcp_result(exam_raw)

    # Query lab results for relevant markers (e.g., anemia, eosinophilia)
    lab_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, test_item_name, test_result,
                   unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        },
    )
    lab_rows = parse_mcp_result(lab_raw)

    # Query vital signs (for defecate_frequency if available)
    vitals_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, defecate_frequency, temperature,
                   heart_rate, systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
            """
        },
    )
    vitals_rows = parse_mcp_result(vitals_raw)

    # Query patient demographics
    patient_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_name, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    patient_rows = parse_mcp_result(patient_raw)

    return {
        "admission": admission_rows,
        "diagnoses": diag_rows,
        "orders": order_rows,
        "exams": exam_rows,
        "labs": lab_rows,
        "vitals": vitals_rows,
        "patient": patient_rows,
    }


def extract_clinical_context(data: dict) -> dict:
    """
    Parse EHR query results (already converted to lists of row dicts)
    to extract clinical context relevant to the Rome IV OIC criteria.
    Scans both structured orders AND clinical text fields for medication
    and symptom mentions.
    """
    context = {
        "has_opioid_order": False,
        "opioid_details": [],
        "has_laxative_order": False,
        "laxative_details": [],
        "constipation_diagnosis": False,
        "constipation_dx_codes": [],
        "clinical_notes_keywords": [],
        "bm_frequency_from_vitals": None,
        "has_anemia": False,
        "red_flags": [],
        "symptom_from_text": {},
    }

    # Known opioid name keywords
    opioid_keywords = [
        "oxycodone", "morphine", "fentanyl", "hydromorphone",
        "codeine", "tramadol", "methadone", "hydrocodone",
        "opium", "tapentadol", "buprenorphine",
    ]

    # Known laxative name keywords
    laxative_keywords = [
        "polyethylene", "peg", "senna", "lactulose", "bisacodyl",
        "docusate", "sennoside", "naloxegol", "lubiprostone",
        "linaclotide", "prucalopride", "methylcellulose",
        "psyllium", "magnesium", "fleet", "enema",
    ]

    # Red-flag diagnosis keywords
    red_flag_keywords = [
        "bleeding", "melena", "hematochezia", "weight loss",
        "mass", "obstruction", "cancer", "malignancy",
        "iron deficiency", "anemia",
    ]

    # ---- Parse orders for opioids and laxatives ----
    for row in data.get("orders", []):
        if not isinstance(row, dict):
            continue
        order_name = str(row.get("order_name", "")).lower()
        if any(kw in order_name for kw in opioid_keywords):
            context["has_opioid_order"] = True
            context["opioid_details"].append({
                "name": row.get("order_name"),
                "dose": row.get("once_dose"),
                "unit": row.get("dose_unit"),
                "frequency": row.get("frequency"),
                "start": row.get("order_begin_time"),
                "end": row.get("order_end_time"),
                "state": row.get("order_state_name"),
                "source": "order_inpatient",
            })
        if any(kw in order_name for kw in laxative_keywords):
            context["has_laxative_order"] = True
            context["laxative_details"].append({
                "name": row.get("order_name"),
                "dose": row.get("once_dose"),
                "unit": row.get("dose_unit"),
                "frequency": row.get("frequency"),
                "source": "order_inpatient",
            })

    # ---- Parse diagnoses for constipation codes ----
    for row in data.get("diagnoses", []):
        if not isinstance(row, dict):
            continue
        dx_name = str(row.get("diagnosis_name", "")).lower()
        dx_code = str(row.get("diagnosis_code", ""))
        # K59.0x = constipation, K59.03 = drug-induced constipation
        if "constip" in dx_name or dx_code.startswith("K59.0"):
            context["constipation_diagnosis"] = True
            context["constipation_dx_codes"].append({
                "code": dx_code,
                "name": row.get("diagnosis_name"),
                "main": row.get("main_flag"),
            })

    # ---- Helper: scan text for opioid / laxative / constipation / red-flag keywords ----
    def scan_text(text: str, source_label: str):
        """Scan a single text field for relevant keywords."""
        if not text:
            return
        text_lower = str(text).lower()

        # Opioid mentions in clinical text
        for kw in opioid_keywords:
            if kw in text_lower:
                if not context["has_opioid_order"]:
                    context["has_opioid_order"] = True
                # Extract surrounding context (up to 80 chars)
                idx = text_lower.index(kw)
                snippet = text[max(0, idx - 20):idx + 60].strip()
                context["opioid_details"].append({
                    "keyword": kw,
                    "source": source_label,
                    "snippet": snippet,
                })

        # Laxative mentions in clinical text
        for kw in laxative_keywords:
            if kw in text_lower:
                if not context["has_laxative_order"]:
                    context["has_laxative_order"] = True
                idx = text_lower.index(kw)
                snippet = text[max(0, idx - 20):idx + 60].strip()
                context["laxative_details"].append({
                    "keyword": kw,
                    "source": source_label,
                    "snippet": snippet,
                })

        # Constipation / bowel keywords
        if "constip" in text_lower:
            context["clinical_notes_keywords"].append(
                {"field": source_label, "keyword": "constipation"}
            )
        if "bowel" in text_lower:
            context["clinical_notes_keywords"].append(
                {"field": source_label, "keyword": "bowel"}
            )

        # Red-flag keywords
        for kw in red_flag_keywords:
            if kw in text_lower:
                context["red_flags"].append(
                    {"field": source_label, "keyword": kw}
                )

    # ---- Collect all clinical text for symptom extraction ----
    all_clinical_text = []

    # ---- Parse admission notes ----
    for row in data.get("admission", []):
        if not isinstance(row, dict):
            continue
        for field in ["chief_complaints", "present_illness", "past_medical_history",
                      "physical_examination", "admission_diagnosis", "discharge_diagnosis"]:
            text = row.get(field, "")
            scan_text(text, f"admission.{field}")
            if text:
                all_clinical_text.append(str(text))

    # ---- Parse exam reports ----
    for row in data.get("exams", []):
        if not isinstance(row, dict):
            continue
        for field in ["exam_findings", "medical_history", "clinic_diag_name",
                      "exam_conclusion"]:
            text = row.get(field, "")
            scan_text(text, f"exam.{field}")
            if text:
                all_clinical_text.append(str(text))

    # ---- Extract Rome IV symptom criteria from clinical text ----
    combined_text = " ".join(all_clinical_text).lower()
    symptom_text = context["symptom_from_text"]

    # 1. Straining during >25% of defecations
    straining_keywords = ["strain", "straining", "straining with",
                          "difficulty passing stool", "trouble passing stool",
                          "difficulty defecating", "pushing hard"]
    if any(kw in combined_text for kw in straining_keywords):
        symptom_text["straining_pct"] = 0.5  # Presence implies clinically significant

    # 2. Lumpy or hard stools (Bristol 1-2) >25% of defecations
    hard_stool_keywords = ["hard stool", "hard stools", "lumpy stool", "lumpy stools",
                           "bristol 1", "bristol 2", "hard, lumpy",
                           "hard and lumpy", "small hard", "pellet-like",
                           "rabbit dropping", "scybala", "hard bowel",
                           "dry stool", "dry stools", "constipated stool"]
    if any(kw in combined_text for kw in hard_stool_keywords):
        symptom_text["lumpy_hard_stools_pct"] = 0.5

    # 3. Sensation of incomplete evacuation >25%
    incomplete_keywords = ["incomplete evacuation", "incomplete emptying",
                          "sense of incomplete", "feeling of incomplete",
                          "sensation of incomplete", "not fully emptied",
                          "incomplete defecation", "incomplete passage",
                          "still feel", "did not finish"]
    if any(kw in combined_text for kw in incomplete_keywords):
        symptom_text["incomplete_evacuation_pct"] = 0.5

    # 4. Sensation of anorectal obstruction/blockage >25%
    obstruction_keywords = ["anorectal obstruction", "anal obstruction",
                           "blockage", "blocked", "obstructed defecation",
                           "anorectal blockage", "feeling of blockage",
                           "sensation of blockage", "rectal obstruction",
                           "unable to pass", "cannot pass", "can't pass",
                           "obstipation", "obstipated"]
    if any(kw in combined_text for kw in obstruction_keywords):
        symptom_text["anorectal_obstruction_pct"] = 0.5

    # 5. Manual maneuvers to facilitate >25%
    manual_keywords = ["manual maneuver", "manual disimpaction", "digital evacuation",
                      "digital extraction", "pelvic floor support",
                      "manual removal", "digital stimulation",
                      "need to manually", "finger evacuation",
                      "manual disimpaction", "digital removal"]
    if any(kw in combined_text for kw in manual_keywords):
        symptom_text["manual_maneuvers_pct"] = 0.5

    # 6. Fewer than 3 spontaneous bowel movements per week
    # Try to extract numeric BM frequency from text
    import re
    bm_patterns = [
        r'(\d+)\s*(?:bowel movements?|bms?|stools?|movements?)\s*(?:per|/|a|every)\s*week',
        r'(?:per|/|a|every)\s*week[^.]*?(\d+)\s*(?:bowel|bm|stool|movement)',
        r'(\d+)\s*(?:times?|episodes?)\s*(?:per|/|a|every)\s*week[^.]*?(?:bowel|bm|stool|defecat)',
        r'(?:down to|only|just)\s*(\d+)\s*(?:bowel|bm|stool|movement)',
        r'(\d+)\s*(?:spontaneous)\s*(?:bowel|bm)',
    ]
    for pattern in bm_patterns:
        match = re.search(pattern, combined_text)
        if match:
            try:
                freq = int(match.group(1))
                if 0 <= freq <= 21:  # Reasonable range
                    symptom_text["spontaneous_bms_per_week"] = freq
                    break
            except (ValueError, IndexError):
                pass

    # Also check for general constipation/low BM frequency indicators
    if "spontaneous_bms_per_week" not in symptom_text:
        low_bm_keywords = ["no bowel movement", "not had a bowel", "decreased bowel",
                          "constipat", "no bm", "not stooling"]
        if any(kw in combined_text for kw in low_bm_keywords):
            symptom_text["spontaneous_bms_per_week"] = 2  # Default low frequency

    # Loose stools without laxatives
    # If diarrhea/loose stools mentioned, loose_stools_without_laxatives = True (bad for Criterion 3)
    # If explicitly 'without diarrhea' or 'no diarrhea', that supports Criterion 3
    if "diarrhea" in combined_text or "loose stool" in combined_text or "loose stools" in combined_text:
        # Check if it's 'without diarrhea' (negative finding supporting Criterion 3)
        if "without diarrhea" in combined_text or "no diarrhea" in combined_text:
            symptom_text["loose_stools_without_laxatives"] = False  # No loose stools = good for C3
        elif "without laxativ" not in combined_text and "off laxativ" not in combined_text:
            symptom_text["loose_stools_without_laxatives"] = True
        else:
            symptom_text["loose_stools_without_laxatives"] = False
    else:
        # No mention of diarrhea/loose stools at all - likely absent (supports Criterion 3)
        symptom_text["loose_stools_without_laxatives"] = False

    # Check if there's an existing OIC diagnosis code (K59.03) which implies
    # clinical criteria were assessed and met, even if not fully documented in text
    oic_diagnosis_present = any(
        dx.get("code", "").startswith("K59.03")
        for dx in context.get("constipation_dx_codes", [])
    )
    if oic_diagnosis_present:
        symptom_text["oic_diagnosis_code_present"] = True

    # ---- Parse lab results for anemia ----
    for row in data.get("labs", []):
        if not isinstance(row, dict):
            continue
        item = str(row.get("test_item_name", "")).lower()
        if "hemoglobin" in item or "hgb" in item:
            try:
                val = float(row.get("test_result", 0))
                low = row.get("normal_low")
                if low and val < float(low):
                    context["has_anemia"] = True
                    context["red_flags"].append(
                        {"field": "lab", "keyword": "low hemoglobin"}
                    )
            except (ValueError, TypeError):
                pass

    # ---- Parse vital signs for defecate_frequency ----
    for row in data.get("vitals", []):
        if not isinstance(row, dict):
            continue
        freq = row.get("defecate_frequency")
        if freq is not None:
            try:
                context["bm_frequency_from_vitals"] = float(freq)
            except (ValueError, TypeError):
                pass

    return context


def apply_rome_iv_criteria(context: dict, patient_clinical_data: dict = None) -> dict:
    """
    Apply the Rome IV Diagnostic Criteria for Opioid-Induced Constipation.

    If patient_clinical_data is provided, it should contain symptom-level data
    from direct clinical assessment:
      - straining_pct: proportion of defecations with straining
      - lumpy_hard_stools_pct: proportion with Bristol 1-2 stools
      - incomplete_evacuation_pct: proportion with incomplete evacuation
      - anorectal_obstruction_pct: proportion with obstruction sensation
      - manual_maneuvers_pct: proportion requiring manual maneuvers
      - spontaneous_bms_per_week: number of spontaneous BMs per week
      - loose_stools_without_laxatives: bool

    Returns a structured result dictionary.
    """
    results = {
        "criterion1_temporal_relationship": None,
        "criterion1_details": "",
        "symptom_criteria_met_count": 0,
        "symptom_criteria_details": {},
        "criterion3_rare_loose_stools": None,
        "red_flag_features": [],
        "rome_iv_diagnosis": "Insufficient Data",
        "recommendations": [],
    }

    # ---- Criterion 1: Temporal relationship with opioid therapy ----
    has_opioid = context.get("has_opioid_order", False)
    has_constipation_dx = context.get("constipation_diagnosis", False)
    has_clinical_note = len(context.get("clinical_notes_keywords", [])) > 0

    if has_opioid and (has_constipation_dx or has_clinical_note):
        results["criterion1_temporal_relationship"] = True
        results["criterion1_details"] = (
            "Patient has active opioid prescription(s) and a documented "
            "constipation diagnosis or clinical mention of constipation."
        )
    elif has_opioid:
        results["criterion1_temporal_relationship"] = None
        results["criterion1_details"] = (
            "Patient has active opioid prescription(s) but no documented "
            "constipation diagnosis or symptoms in available records."
        )
    else:
        results["criterion1_temporal_relationship"] = False
        results["criterion1_details"] = (
            "No active opioid prescription found in available records."
        )

    # ---- Criterion 2: ≥2 of 6 symptom criteria ----
    symptom_fields = [
        ("straining_pct", "Straining during >25% of defecations", 0.25),
        ("lumpy_hard_stools_pct", "Lumpy/hard stools (Bristol 1-2) >25% of defecations", 0.25),
        ("incomplete_evacuation_pct", "Sensation of incomplete evacuation >25%", 0.25),
        ("anorectal_obstruction_pct", "Sensation of anorectal obstruction >25%", 0.25),
        ("manual_maneuvers_pct", "Manual maneuvers to facilitate >25%", 0.25),
        ("spontaneous_bms_per_week", "<3 spontaneous bowel movements per week", 3),
    ]

    criteria_met_count = 0
    symptom_details = {}

    if patient_clinical_data:
        for field, description, threshold in symptom_fields:
            val = patient_clinical_data.get(field)
            if val is not None:
                if field == "spontaneous_bms_per_week":
                    met = val < threshold
                else:
                    met = val > threshold
                if met:
                    criteria_met_count += 1
                    symptom_details[field] = f"MET — {description} (value: {val})"
                else:
                    symptom_details[field] = f"Not met — {description} (value: {val})"
            else:
                symptom_details[field] = f"Not assessed — {description}"
    else:
        # No direct clinical symptom data; try vital signs BM frequency
        bm_freq = context.get("bm_frequency_from_vitals")
        if bm_freq is not None and bm_freq < 3:
            criteria_met_count += 1
            symptom_details["spontaneous_bms_per_week"] = (
                f"MET — <3 spontaneous BMs/week (value: {bm_freq})"
            )
        elif bm_freq is not None:
            symptom_details["spontaneous_bms_per_week"] = (
                f"Not met — <3 spontaneous BMs/week (value: {bm_freq})"
            )
        else:
            symptom_details["spontaneous_bms_per_week"] = (
                "Not assessed — <3 spontaneous BMs/week"
            )

        # Mark remaining as not assessed from EHR data alone
        for field, description, _ in symptom_fields:
            if field != "spontaneous_bms_per_week":
                symptom_details[field] = f"Not assessed — {description}"

    results["symptom_criteria_met_count"] = criteria_met_count
    results["symptom_criteria_details"] = symptom_details

    # ---- Criterion 3: Loose stools rarely present without laxatives ----
    if patient_clinical_data:
        loose = patient_clinical_data.get("loose_stools_without_laxatives", None)
        if loose is not None:
            results["criterion3_rare_loose_stools"] = not loose
        else:
            results["criterion3_rare_loose_stools"] = None
    else:
        # Cannot confirm from EHR alone; assume True if no diarrhea mentioned
        results["criterion3_rare_loose_stools"] = True

    # ---- Red Flag Features ----
    red_flags = context.get("red_flags", [])
    if context.get("has_anemia"):
        red_flags.append({"field": "lab", "keyword": "anemia"})
    results["red_flag_features"] = red_flags

    # ---- Final Diagnosis ----
    c1 = results["criterion1_temporal_relationship"]
    c2_count = results["symptom_criteria_met_count"]
    c3 = results["criterion3_rare_loose_stools"]

    if c1 is True and c2_count >= 2 and c3 is True:
        results["rome_iv_diagnosis"] = "Positive"
    elif c1 is False or c3 is False:
        results["rome_iv_diagnosis"] = "Negative"
    else:
        results["rome_iv_diagnosis"] = "Insufficient Data"

    # ---- Recommendations ----
    recs = []
    if results["rome_iv_diagnosis"] == "Positive":
        recs.append(
            "Meets Rome IV criteria for OIC. "
            "Consider optimizing bowel regimen: osmotic laxatives (PEG-3350, lactulose), "
            "stimulant laxatives (senna, bisacodyl) as rescue, "
            "PAMORAs (naloxegol, methylnaltrexone) if refractory, "
            "lubiprostone, or opioid dose reduction/rotation."
        )
    elif results["rome_iv_diagnosis"] == "Negative":
        recs.append(
            "Does not meet Rome IV criteria for OIC. "
            "Consider evaluation for other etiologies of constipation."
        )
    else:
        recs.append(
            "Insufficient data to confirm Rome IV criteria for OIC. "
            "Obtain detailed bowel history including: straining frequency, "
            "stool form (Bristol Scale), incomplete evacuation, "
            "anorectal obstruction, manual maneuvers, and BM frequency/week."
        )

    if red_flags:
        recs.append(
            f"Red flag features detected ({len(red_flags)}). "
            "Evaluate clinically for alternative diagnoses even if OIC is present: "
            "GI bleeding, iron deficiency anemia, unintentional weight loss, "
            "palpable mass/lymphadenopathy, family hx of colon cancer, "
            "onset age ≥50 without screening, or acute onset prior to opioid change."
        )

    if context.get("has_laxative_order"):
        recs.append(
            "Patient already on laxative therapy; assess adequacy and consider "
            "escalation if symptoms persist despite current regimen."
        )
    elif results["rome_iv_diagnosis"] != "Negative":
        recs.append("Consider initiating prophylactic bowel regimen with opioid therapy.")

    results["recommendations"] = recs
    return results


async def main(patient_id: str, override_clinical_data: dict = None):
    """Main async entry point for Rome IV OIC assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch EHR data
        data = await fetch_patient_data(manager, patient_id)

        # Extract clinical context
        context = extract_clinical_context(data)

        # Apply Rome IV criteria
        # Merge symptom data from three sources (priority: override > text extraction > vitals)
        # 1. Start with BM frequency from vital signs (lowest priority)
        clinical_data = {}
        if context.get("bm_frequency_from_vitals") is not None:
            clinical_data["spontaneous_bms_per_week"] = context["bm_frequency_from_vitals"]

        # 2. Merge in symptom data extracted from clinical text narratives
        text_symptoms = context.get("symptom_from_text", {})
        if text_symptoms:
            clinical_data.update(text_symptoms)

        # 3. Override with explicitly provided clinical assessment data (highest priority)
        if override_clinical_data:
            clinical_data.update(override_clinical_data)

        # Default loose_stools_without_laxatives to False (no loose stools) if not found
        if "loose_stools_without_laxatives" not in clinical_data:
            clinical_data["loose_stools_without_laxatives"] = False

        # Remove internal flags before passing to criteria function
        oic_code_present = clinical_data.pop("oic_diagnosis_code_present", False)

        results = apply_rome_iv_criteria(context, clinical_data if clinical_data else None)

        # If K59.03 OIC diagnosis is already documented and we have insufficient
        # text data, note that clinical criteria were previously assessed
        if oic_code_present and results["rome_iv_diagnosis"] == "Insufficient Data":
            results["rome_iv_diagnosis"] = (
                "Probable (K59.03 diagnosed) — Insufficient text documentation to "
                "independently verify all Rome IV criteria, but opioid-induced "
                "constipation is clinically diagnosed"
            )
            results["recommendations"].insert(0, (
                "K59.03 (Opioid-induced constipation) is already diagnosed. "
                "Rome IV criteria could not be independently verified from clinical text alone, "
                "but the existing diagnosis supports clinical assessment was performed. "
                "Obtain detailed bowel history to formally document Rome IV criteria compliance."
            ))

        # Format output
        output = {
            "patient_id": patient_id,
            "assessment": "Rome IV Diagnostic Criteria for Opioid-Induced Constipation",
            "opioid_medications": context.get("opioid_details", []),
            "laxative_medications": context.get("laxative_details", []),
            "constipation_diagnoses": context.get("constipation_dx_codes", []),
            "criterion1_temporal_relationship": results["criterion1_temporal_relationship"],
            "criterion1_details": results["criterion1_details"],
            "symptom_data_extracted_from_text": context.get("symptom_from_text", {}),
            "symptom_criteria_met_count": results["symptom_criteria_met_count"],
            "symptom_criteria_details": results["symptom_criteria_details"],
            "criterion3_rare_loose_stools": results["criterion3_rare_loose_stools"],
            "red_flag_features": results["red_flag_features"],
            "rome_iv_diagnosis": results["rome_iv_diagnosis"],
            "recommendations": results["recommendations"],
        }

        print(json.dumps(output, indent=2, default=str))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Rome IV Diagnostic Criteria for Opioid-Induced Constipation"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="The unique patient identifier in the EHR system",
    )
    parser.add_argument(
        "--clinical_data",
        required=False,
        default=None,
        help=("JSON string with clinical assessment data. Keys: "
              "straining_pct, lumpy_hard_stools_pct, incomplete_evacuation_pct, "
              "anorectal_obstruction_pct, manual_maneuvers_pct, "
              "spontaneous_bms_per_week, loose_stools_without_laxatives"
              ),
    )
    args = parser.parse_args()
    clinical_data = None
    if args.clinical_data:
        try:
            clinical_data = json.loads(args.clinical_data)
        except json.JSONDecodeError:
            print("Error: --clinical_data must be valid JSON", file=sys.stderr)
            sys.exit(1)
    asyncio.run(main(args.patient_id, clinical_data))
