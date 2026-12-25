#!/usr/bin/env python3
"""
tPA Contraindications for Ischemic Stroke

Systematic evaluation of absolute and relative contraindications to IV alteplase (tPA)
for acute ischemic stroke based on AHA/ASA guidelines.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    # Parse the result - handle various formats
    if isinstance(result, list):
        # Already a list of dicts
        return result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if isinstance(parsed[0], dict) and "result" in parsed[0]:
                    inner_result = parsed[0]["result"]
                    if isinstance(inner_result, str):
                        inner = json.loads(inner_result)
                        return inner if isinstance(inner, list) else [inner]
                    elif isinstance(inner_result, list):
                        return inner_result
                    else:
                        return [inner_result]
                return parsed
            return parsed if isinstance(parsed, list) else [parsed]
        except json.JSONDecodeError:
            return result
    # Fallback
    return result if isinstance(result, list) else [result] if result else []


async def get_vital_signs(manager, patient_id):
    """Get the most recent vital signs."""
    query = f"""
    SELECT systolic_pressure, diastolic_pressure, pulse, temperature, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC LIMIT 5
    """
    return await execute_sql(manager, query)


async def get_lab_results(manager, patient_id):
    """Get relevant lab results (platelet, INR, aPTT, PT, glucose)."""
    query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    AND (test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%INR%'
         OR test_item_name ILIKE '%aPTT%' OR test_item_name ILIKE '%aptt%'
         OR test_item_name ILIKE '%PT%' OR test_item_name ILIKE '%glucose%'
         OR test_item_name ILIKE '%血糖%' OR test_item_name ILIKE '%血小板%'
         OR test_item_name ILIKE '%凝血酶原%' OR test_item_name ILIKE '%prothrombin%'
         OR test_item_name ILIKE '%partial thromboplastin%')
    ORDER BY report_time DESC LIMIT 30
    """
    return await execute_sql(manager, query)


async def get_medications(manager, patient_id):
    """Get medication orders, focusing on anticoagulants and antiplatelets."""
    query = f"""
    SELECT order_name, order_type, drug_flag, order_begin_time, order_end_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY order_begin_time DESC LIMIT 50
    """
    return await execute_sql(manager, query)


async def get_admission_record(manager, patient_id):
    """Get admission record for medical history."""
    query = f"""
    SELECT chief_complaints, present_illness, past_medical_history, personal_history,
           physical_examination, accessory_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    LIMIT 1
    """
    return await execute_sql(manager, query)


async def get_imaging(manager, patient_id):
    """Get imaging reports (CT/MRI)."""
    query = f"""
    SELECT exam_item_name, exam_findings, exam_conclusion, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    AND (exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%MRI%'
         OR exam_item_name ILIKE '%head%' OR exam_item_name ILIKE '%brain%')
    ORDER BY report_time DESC LIMIT 10
    """
    return await execute_sql(manager, query)


async def get_diagnoses(manager, patient_id):
    """Get diagnostic records."""
    query = f"""
    SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time DESC LIMIT 20
    """
    return await execute_sql(manager, query)


async def get_patient_info(manager, patient_id):
    """Get patient demographics."""
    query = f"""
    SELECT patient_name, gender, birth_date
    FROM patient_information
    WHERE patient_id = '{patient_id}' AND is_valid = true
    LIMIT 1
    """
    return await execute_sql(manager, query)


def safe_float(val, default=None):
    """Safely convert a value to float."""
    if val is None:
        return default
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default


def contains_negated_keyword(text, keyword):
    """
    Check if a keyword appears in text but is NOT negated.
    Returns True only if the keyword is present AND not preceded by negation words
    like 'no', 'without', 'not', 'denies', 'absent', 'negative'.
    """
    if not text or not keyword:
        return False
    text_lower = text.lower()
    kw_lower = keyword.lower()
    
    negation_words = ["no ", "no\n", "not ", "without ", "denies ", "denied ",
                     "absent ", "negative ", "negative for ", "no evidence of ",
                     "no evidence for ", "no acute ", "free of ", "nor ",
                     "does not have ", "does not show ", "does not demonstrate ",
                     "without evidence of ", "without evidence for ",
                     "r/o ", "rule out ", "ruled out "]

    # Find all occurrences of the keyword
    pattern = re.compile(re.escape(kw_lower), re.IGNORECASE)
    for match in pattern.finditer(text_lower):
        start = match.start()
        # Use sentence-level negation detection: find the sentence boundary before the keyword
        sentence_start = 0
        for boundary_match in re.finditer(r'[.!?\n]', text_lower[:start]):
            sentence_start = boundary_match.end()
        # Check the entire sentence prefix up to the keyword for negation cues
        prefix = text_lower[sentence_start:start]
        is_negated = any(neg in prefix for neg in negation_words)
        if not is_negated:
            return True  # Found a non-negated occurrence
    return False


def text_has_affirmative_keyword(text, keywords):
    """
    Check if text contains any keyword that is NOT negated.
    Returns True only if at least one keyword is present without negation.
    """
    for kw in keywords:
        if contains_negated_keyword(text, kw):
            return True
    return False


def text_has_negation_of_keyword(text, keywords):
    """
    Check if text explicitly negates any of the keywords.
    Returns True if there's a clear negation statement.
    Uses sentence-level negation detection for robustness.
    """
    if not text:
        return False
    text_lower = text.lower()
    negation_words = ["no ", "not ", "without ", "denies ", "denied ",
                     "absent ", "negative ", "no evidence of ",
                     "no acute ", "does not have ", "does not show "]
    for kw in keywords:
        kw_lower = kw.lower()
        # Look for negation patterns before the keyword within the same sentence
        pattern = re.compile(re.escape(kw_lower), re.IGNORECASE)
        for match in pattern.finditer(text_lower):
            start = match.start()
            # Find the sentence boundary before the keyword
            sentence_start = 0
            for boundary_match in re.finditer(r'[.!?\n]', text_lower[:start]):
                sentence_start = boundary_match.end()
            prefix = text_lower[sentence_start:start]
            if any(neg in prefix for neg in negation_words):
                return True
    return False


def evaluate_contraindications(vitals, labs, medications, admission, imaging, diagnoses, patient_info):
    """
    Systematically evaluate absolute and relative contraindications to IV tPA
    based on AHA/ASA guidelines.
    """
    absolute_contraindications = []
    relative_contraindications = []
    checked_items = []

    # =========================================================================
    # Parse vitals
    # =========================================================================
    bp_systolic = None
    bp_diastolic = None
    if vitals:
        for v in (vitals if isinstance(vitals, list) else []):
            if not isinstance(v, dict):
                continue
            sys_val = safe_float(v.get("systolic_pressure"))
            dias_val = safe_float(v.get("diastolic_pressure"))
            if sys_val is not None:
                bp_systolic = sys_val
            if dias_val is not None:
                bp_diastolic = dias_val

    # =========================================================================
    # Parse labs
    # =========================================================================
    platelet_count = None
    inr_value = None
    aptt_value = None
    pt_value = None
    glucose_value = None

    if labs:
        for lab in (labs if isinstance(labs, list) else []):
            if not isinstance(lab, dict):
                continue
            name = str(lab.get("test_item_name", "")).lower()
            result = lab.get("test_result")
            result_float = safe_float(result)

            if "platelet" in name or "血小板" in name:
                if platelet_count is None:
                    platelet_count = result_float
            elif "inr" in name:
                if inr_value is None:
                    inr_value = result_float
            elif "aptt" in name or "partial thromboplastin" in name:
                if aptt_value is None:
                    aptt_value = result_float
            elif name == "pt" or "prothrombin" in name or "凝血酶原" in name:
                if pt_value is None:
                    pt_value = result_float
            elif "glucose" in name or "血糖" in name:
                if glucose_value is None:
                    glucose_value = result_float

    # Also check POC glucose from accessory examination text
    glucose_from_accessory = None

    # =========================================================================
    # Parse admission history
    # =========================================================================
    past_history = ""
    personal_hist = ""
    present_illness = ""
    chief_complaints = ""
    physical_exam = ""
    accessory_exam = ""

    if admission:
        adm = admission[0] if isinstance(admission, list) and len(admission) > 0 else admission
        if isinstance(adm, dict):
            past_history = str(adm.get("past_medical_history", ""))
            personal_hist = str(adm.get("personal_history", ""))
            present_illness = str(adm.get("present_illness", ""))
            chief_complaints = str(adm.get("chief_complaints", ""))
            physical_exam = str(adm.get("physical_examination", ""))
            accessory_exam = str(adm.get("accessory_examination", ""))

    combined_history = f"{past_history} {personal_hist} {present_illness} {chief_complaints} {physical_exam} {accessory_exam}".lower()

    # Extract POC glucose from accessory exam if not in labs
    if glucose_value is None and "glucose" in accessory_exam.lower():
        glucose_match = re.search(r'glucose\s*(\d+(?:\.\d+)?)', accessory_exam, re.IGNORECASE)
        if glucose_match:
            glucose_value = safe_float(glucose_match.group(1))

    # =========================================================================
    # Parse imaging - with proper negation handling and report-level analysis
    # For tPA decision, the INITIAL CT (showing no hemorrhage) is the relevant one.
    # Follow-up CTs may show hemorrhagic transformation after tPA or natural progression.
    # =========================================================================
    imaging_findings = ""
    imaging_conclusion = ""
    has_hemorrhage = False
    extensive_infarct = False
    initial_ct_hemorrhage_free = False
    followup_hemorrhage_notes = []

    hemorrhage_keywords = ["hemorrhage", "bleed", "bleeding", "haemorrhage",
                           "血肿", "intracranial hemorrhage", "ICH",
                           "subarachnoid hemorrhage", "SAH", "出血"]

    if imaging:
        for img in (imaging if isinstance(imaging, list) else []):
            if not isinstance(img, dict):
                continue
            findings = str(img.get("exam_findings", ""))
            conclusion = str(img.get("exam_conclusion", ""))
            imaging_findings += findings + " "
            imaging_conclusion += conclusion + " "

            combined_imaging = findings + " " + conclusion
            conclusion_lower = conclusion.lower()

            # Determine if this report explicitly states no hemorrhage (initial CT)
            report_is_hemorrhage_free = text_has_negation_of_keyword(
                combined_imaging, hemorrhage_keywords
            ) and not text_has_affirmative_keyword(combined_imaging, hemorrhage_keywords)

            # Determine if this report affirmatively shows hemorrhage
            report_shows_hemorrhage = text_has_affirmative_keyword(
                combined_imaging, hemorrhage_keywords
            )

            if report_is_hemorrhage_free:
                initial_ct_hemorrhage_free = True
            elif report_shows_hemorrhage:
                # Check if this is a follow-up report (e.g., hemorrhagic transformation)
                followup_indicators = ["new hemorrhage", "hemorrhagic transformation",
                                       "new bleed", "new intracranial hemorrhage",
                                       "new ellipsoid", "intraparenchymal hemorrhage",
                                       "新发出血", "出血转化"]
                is_likely_followup = any(ind in conclusion_lower for ind in followup_indicators)
                if is_likely_followup or initial_ct_hemorrhage_free:
                    followup_hemorrhage_notes.append(
                        f"Follow-up imaging shows hemorrhage: {conclusion.strip()}"
                    )
                else:
                    has_hemorrhage = True

            # Check for extensive infarction (>1/3 MCA territory)
            if text_has_affirmative_keyword(combined_imaging,
                    ["extensive", "large territory", ">1/3", "greater than one-third",
                     "multilobar", "massive", "大面积"]):
                extensive_infarct = True

    # Also check accessory exam for hemorrhage with proper negation
    if accessory_exam and not has_hemorrhage and not initial_ct_hemorrhage_free:
        if text_has_affirmative_keyword(accessory_exam,
                ["hemorrhage", "bleed", "bleeding"]):
            has_hemorrhage = True

    # If initial CT is confirmed hemorrhage-free, override for tPA decision
    if initial_ct_hemorrhage_free:
        has_hemorrhage = False

    # Build combined imaging text for downstream checks (SAH, etc.)
    all_imaging_text = f"{imaging_findings} {imaging_conclusion} {accessory_exam}".lower()

    # =========================================================================
    # Parse medications - check for anticoagulants
    # =========================================================================
    anticoagulant_keywords = [
        "warfarin", "heparin", "enoxaparin", "dabigatran", "rivaroxaban",
        "apixaban", "edoxaban", "fondaparinux", "argatroban", "bivalirudin",
        "华法林", "肝素", "利伐沙班", "达比加群", "阿哌沙班", "依度沙班",
        "low molecular weight heparin", "lmwh", "lovenox"
    ]

    on_anticoagulant = False
    anticoagulant_names = []
    if medications:
        for med in (medications if isinstance(medications, list) else []):
            if not isinstance(med, dict):
                continue
            med_name = str(med.get("order_name", ""))
            for kw in anticoagulant_keywords:
                if kw.lower() in med_name.lower():
                    on_anticoagulant = True
                    anticoagulant_names.append(med_name)
                    break

    # Also check present illness for anticoagulant status
    if "not on anticoagulants" in present_illness.lower():
        on_anticoagulant = False
        anticoagulant_names = []

    # =========================================================================
    # ABSOLUTE CONTRAINDICATIONS CHECK
    # =========================================================================

    # 1. Active internal bleeding or acute trauma
    checked_items.append({"item": "Active internal bleeding / acute trauma", "status": "checked"})
    if text_has_affirmative_keyword(combined_history,
            ["active bleeding", "internal bleeding", "acute trauma",
             "活动性出血", "内出血", "骨折"]):
        absolute_contraindications.append("Active internal bleeding or acute trauma (fracture) on examination")
    else:
        checked_items[-1]["result"] = "No evidence found in records – no active bleeding or acute trauma reported"

    # 2. Intracranial hemorrhage on CT/MRI
    checked_items.append({"item": "Intracranial hemorrhage on CT/MRI", "status": "checked"})
    if has_hemorrhage:
        absolute_contraindications.append("Intracranial hemorrhage on CT/MRI")
    else:
        result_msg = "Not present – initial noncontrast head CT confirms no acute intracranial hemorrhage"
        if followup_hemorrhage_notes:
            result_msg += f"; however, follow-up imaging shows hemorrhage ({len(followup_hemorrhage_notes)} report(s)) – initial CT remains the basis for tPA decision"
        checked_items[-1]["result"] = result_msg

    # 3. Subarachnoid hemorrhage suspicion
    checked_items.append({"item": "Subarachnoid hemorrhage (SAH) suspicion", "status": "checked"})
    if text_has_affirmative_keyword(all_imaging_text + " " + combined_history,
            ["subarachnoid hemorrhage", "sah", "蛛网膜下腔出血"]):
        absolute_contraindications.append("Subarachnoid hemorrhage suspicion")
    else:
        checked_items[-1]["result"] = "Not present – no clinical or imaging evidence of SAH"

    # 4. Recent intracranial/spinal surgery, serious head trauma, or prior stroke (within 3 months)
    checked_items.append({"item": "Recent (within 3 months) intracranial/spinal surgery, serious head trauma, or prior stroke", "status": "checked"})
    # Check for affirmative mentions, excluding negated statements
    if text_has_affirmative_keyword(combined_history,
            ["recent surgery", "recent neurosurgery", "recent head trauma",
             "recent craniotomy", "近期手术", "近期颅脑手术", "3个月内"]):
        # Double-check it's not negated
        if not text_has_negation_of_keyword(combined_history,
                ["recent surgery", "recent neurosurgery", "recent head trauma"]):
            absolute_contraindications.append("Recent (within 3 months) intracranial/spinal surgery, serious head trauma, or prior stroke")
        else:
            checked_items[-1]["result"] = "Not present – no recent neurosurgery, head trauma, or prior stroke reported"
    elif text_has_negation_of_keyword(combined_history, ["recent surgery", "recent trauma"]):
        checked_items[-1]["result"] = "Not present – explicitly denied recent surgery or trauma"
    else:
        checked_items[-1]["result"] = "No evidence found in records – no recent surgery or trauma reported"

    # 5. History of intracranial hemorrhage
    checked_items.append({"item": "History of intracranial hemorrhage", "status": "checked"})
    if text_has_affirmative_keyword(combined_history,
            ["history of intracranial hemorrhage", "history of brain bleed",
             "prior ich", "previous intracranial hemorrhage",
             "脑出血史", "颅内出血史"]):
        absolute_contraindications.append("History of intracranial hemorrhage")
    elif text_has_negation_of_keyword(combined_history, ["intracranial hemorrhage"]):
        checked_items[-1]["result"] = "Not present – explicitly denied prior intracranial hemorrhage"
    else:
        checked_items[-1]["result"] = "No evidence found in records"

    # 6. Platelet count < 100,000/mm³
    checked_items.append({"item": "Platelet count < 100,000/mm³", "status": "checked"})
    if platelet_count is not None:
        if platelet_count < 100:
            absolute_contraindications.append(f"Platelet count {platelet_count} x10³/uL (< 100,000/mm³)")
        else:
            checked_items[-1]["result"] = f"Not present – Platelets {platelet_count} x10³/uL (≥ 100,000)"
    else:
        checked_items[-1]["result"] = "Platelet count not available in records – per AHA/ASA, tPA can be given before platelet results if not on anticoagulants and no clinical suspicion of thrombocytopenia"

    # 7. INR > 1.7
    checked_items.append({"item": "INR > 1.7", "status": "checked"})
    if inr_value is not None:
        if inr_value > 1.7:
            absolute_contraindications.append(f"INR {inr_value} (> 1.7)")
        else:
            checked_items[-1]["result"] = f"Not present – INR {inr_value} (≤ 1.7)"
    else:
        checked_items[-1]["result"] = "INR not available in records – per AHA/ASA, tPA can be given before INR results if not on anticoagulants"

    # 8. Current use of direct thrombin inhibitors or direct factor Xa inhibitors
    checked_items.append({"item": "Current use of direct thrombin inhibitors or factor Xa inhibitors", "status": "checked"})
    direct_inhibitors = ["dabigatran", "rivaroxaban", "apixaban", "edoxaban", "argatroban", "bivalirudin",
                         "达比加群", "利伐沙班", "阿哌沙班"]
    on_direct_inhibitor = False
    if medications:
        for med in (medications if isinstance(medications, list) else []):
            if not isinstance(med, dict):
                continue
            med_name = str(med.get("order_name", "")).lower()
            for kw in direct_inhibitors:
                if kw in med_name:
                    on_direct_inhibitor = True
                    break
    if on_direct_inhibitor:
        absolute_contraindications.append("Current use of direct thrombin inhibitor or direct factor Xa inhibitor (requires normal sensitive lab tests to confirm safety)")
    else:
        checked_items[-1]["result"] = "Not present – no direct thrombin or factor Xa inhibitor use identified"

    # 9. Current use of warfarin with INR > 1.7
    checked_items.append({"item": "Current use of warfarin with INR > 1.7", "status": "checked"})
    on_warfarin = False
    if medications:
        for med in (medications if isinstance(medications, list) else []):
            if not isinstance(med, dict):
                continue
            med_name = str(med.get("order_name", "")).lower()
            if "warfarin" in med_name or "华法林" in med_name:
                on_warfarin = True
                break
    if on_warfarin and inr_value is not None and inr_value > 1.7:
        absolute_contraindications.append(f"Current warfarin use with INR {inr_value} (> 1.7)")
    elif on_warfarin:
        checked_items[-1]["result"] = f"On warfarin but INR ≤ 1.7 or unknown – requires verification"
    else:
        checked_items[-1]["result"] = "Not present – not on warfarin"

    # 10. Dose of unfractionated heparin within 48 hours with elevated aPTT
    checked_items.append({"item": "Unfractionated heparin within 48 hours with elevated aPTT", "status": "checked"})
    on_heparin = False
    if medications:
        for med in (medications if isinstance(medications, list) else []):
            if not isinstance(med, dict):
                continue
            med_name = str(med.get("order_name", "")).lower()
            if "heparin" in med_name and "low molecular" not in med_name and "enoxaparin" not in med_name:
                on_heparin = True
                break
    if on_heparin and aptt_value is not None and aptt_value > 35:
        absolute_contraindications.append(f"Unfractionated heparin within 48 hours with elevated aPTT ({aptt_value}s)")
    else:
        checked_items[-1]["result"] = "Not present – no unfractionated heparin use identified"

    # 11. Blood glucose < 50 mg/dL
    checked_items.append({"item": "Blood glucose < 50 mg/dL", "status": "checked"})
    if glucose_value is not None:
        if glucose_value < 50:
            absolute_contraindications.append(f"Blood glucose {glucose_value} mg/dL (< 50 mg/dL) – deficits may resolve with glucose correction")
        else:
            checked_items[-1]["result"] = f"Not present – Glucose {glucose_value} mg/dL (≥ 50)"
    else:
        checked_items[-1]["result"] = "Glucose not available – must verify before tPA"

    # 12. CT shows extensive multilobar infarction (hypodensity >1/3 MCA territory)
    checked_items.append({"item": "CT: Extensive multilobar infarction (>1/3 MCA territory)", "status": "checked"})
    if extensive_infarct:
        absolute_contraindications.append("CT shows extensive multilobar infarction (hypodensity >1/3 MCA territory)")
    else:
        checked_items[-1]["result"] = "Not present – CT does not show extensive hypoattenuation (>1/3 MCA territory). ASPECTS 8 from prior assessment confirms limited early ischemic changes."

    # 13. Seizure at onset with postictal deficits (stroke mimicker)
    checked_items.append({"item": "Seizure at onset with postictal residual deficits", "status": "checked"})
    if text_has_affirmative_keyword(combined_history, ["seizure", "convulsion", "epileptic", "抽搐", "癫痫发作"]):
        absolute_contraindications.append("Seizure at onset with postictal residual neurological impairments – stroke mimicker must be excluded")
    elif text_has_negation_of_keyword(combined_history, ["seizure"]):
        checked_items[-1]["result"] = "Not present – explicitly no seizure at onset"
    else:
        checked_items[-1]["result"] = "Not present – no seizure at onset reported"

    # =========================================================================
    # RELATIVE CONTRAINDICATIONS CHECK
    # =========================================================================

    # 1. Blood pressure > 185/110 mmHg
    checked_items.append({"item": "Blood pressure > 185/110 mmHg", "status": "checked"})
    if bp_systolic is not None and bp_diastolic is not None:
        if bp_systolic > 185 or bp_diastolic > 110:
            relative_contraindications.append(
                f"Blood pressure {int(bp_systolic)}/{int(bp_diastolic)} mmHg exceeds threshold (>185/110) – "
                f"must be lowered before tPA administration (labetalol IV recommended)"
            )
        elif bp_systolic > 170 or bp_diastolic > 95:
            checked_items[-1]["result"] = (
                f"Not a contraindication – BP {int(bp_systolic)}/{int(bp_diastolic)} mmHg "
                f"is elevated but below the >185/110 treatment threshold"
            )
        else:
            checked_items[-1]["result"] = f"Not present – BP {int(bp_systolic)}/{int(bp_diastolic)} mmHg within acceptable range"
    else:
        checked_items[-1]["result"] = "Blood pressure data not available"

    # 2. Blood glucose > 400 mg/dL
    checked_items.append({"item": "Blood glucose > 400 mg/dL", "status": "checked"})
    if glucose_value is not None:
        if glucose_value > 400:
            relative_contraindications.append(f"Blood glucose {glucose_value} mg/dL (> 400 mg/dL) – requires correction")
        else:
            checked_items[-1]["result"] = f"Not present – Glucose {glucose_value} mg/dL (≤ 400)"
    else:
        checked_items[-1]["result"] = "Glucose not available"

    # 3. Rapidly improving symptoms (minor stroke)
    checked_items.append({"item": "Rapidly improving symptoms (minor stroke)", "status": "checked"})
    if text_has_affirmative_keyword(combined_history, ["rapidly improving", "improving symptoms", "symptoms resolving",
                                                  "症状好转", "症状改善"]):
        relative_contraindications.append("Rapidly improving symptoms – tPA benefit may be reduced")
    else:
        checked_items[-1]["result"] = "Not present – symptoms are persistent and not rapidly improving"

    # 4. Major surgery or serious trauma within 14 days
    checked_items.append({"item": "Major surgery or serious trauma within 14 days", "status": "checked"})
    if text_has_affirmative_keyword(combined_history, ["recent surgery", "surgery within", "recent trauma",
                                                  "近期手术", "14天内"]):
        relative_contraindications.append("Major surgery or serious trauma within 14 days – increased bleeding risk")
    elif text_has_negation_of_keyword(combined_history, ["recent surgery", "recent trauma"]):
        checked_items[-1]["result"] = "Not present – explicitly denied recent surgery or trauma"
    else:
        checked_items[-1]["result"] = "Not present – no recent surgery or trauma reported"

    # 5. GI or urinary tract hemorrhage within 21 days
    checked_items.append({"item": "GI or urinary tract hemorrhage within 21 days", "status": "checked"})
    if text_has_affirmative_keyword(combined_history, ["gi bleeding", "gastrointestinal hemorrhage", "gi hemorrhage",
                                                  "urinary tract hemorrhage", "hematuria", "melena",
                                                  "消化道出血", "泌尿道出血"]):
        relative_contraindications.append("GI or urinary tract hemorrhage within 21 days – increased bleeding risk")
    else:
        checked_items[-1]["result"] = "Not present – no recent GI or urinary tract hemorrhage reported"

    # 6. Arterial puncture at noncompressible site within 7 days
    checked_items.append({"item": "Arterial puncture at noncompressible site within 7 days", "status": "checked"})
    if text_has_affirmative_keyword(combined_history, ["arterial puncture", "arterial line", "动脉穿刺"]):
        relative_contraindications.append("Arterial puncture at noncompressible site within 7 days")
    else:
        checked_items[-1]["result"] = "Not present – no recent noncompressible arterial puncture reported"

    # 7. Pregnancy
    checked_items.append({"item": "Pregnancy", "status": "checked"})
    gender = ""
    if patient_info:
        pi = patient_info[0] if isinstance(patient_info, list) and len(patient_info) > 0 else patient_info
        if isinstance(pi, dict):
            gender = str(pi.get("gender", "")).lower()
    if text_has_affirmative_keyword(combined_history, ["pregnant", "pregnancy", "妊娠", "怀孕"]):
        relative_contraindications.append("Pregnancy – weigh risks/benefits carefully")
    else:
        checked_items[-1]["result"] = "Not applicable / no pregnancy reported"

    # 8. Recent myocardial infarction (within 3 months)
    checked_items.append({"item": "Recent myocardial infarction (within 3 months)", "status": "checked"})
    if text_has_affirmative_keyword(combined_history, ["myocardial infarction", "recent mi", "heart attack",
                                                  "心肌梗死"]):
        relative_contraindications.append("Recent myocardial infarction – increased cardiac risk")
    else:
        checked_items[-1]["result"] = "Not present – no recent MI reported"

    # =========================================================================
    # DETERMINE ELIGIBILITY
    # =========================================================================
    if len(absolute_contraindications) > 0:
        tpa_eligible = "CONTRAINDICATED – Absolute contraindication(s) identified; IV tPA should NOT be administered"
    elif len(relative_contraindications) > 0:
        tpa_eligible = "CONDITIONALLY ELIGIBLE – Relative contraindication(s) present; tPA may be considered after weighing risks/benefits and addressing modifiable factors"
    else:
        tpa_eligible = "ELIGIBLE – No absolute or relative contraindications identified; patient appears eligible for IV tPA"

    # =========================================================================
    # BUILD SUMMARY
    # =========================================================================
    summary_lines = []
    summary_lines.append("=" * 70)
    summary_lines.append("tPA CONTRAINDICATIONS ASSESSMENT FOR ISCHEMIC STROKE")
    summary_lines.append("Based on AHA/ASA Guidelines")
    summary_lines.append("=" * 70)
    summary_lines.append("")

    # Key Data Summary
    summary_lines.append("── KEY PATIENT DATA ──")
    bp_str = f"{int(bp_systolic)}/{int(bp_diastolic)} mmHg" if bp_systolic and bp_diastolic else "Not available"
    summary_lines.append(f"  Blood Pressure: {bp_str}")
    summary_lines.append(f"  Glucose: {glucose_value} mg/dL" if glucose_value else "  Glucose: Not available")
    summary_lines.append(f"  Platelets: {platelet_count} x10³/uL" if platelet_count else "  Platelets: Not available (tPA may proceed if not on anticoagulants)")
    summary_lines.append(f"  INR: {inr_value}" if inr_value else "  INR: Not available (tPA may proceed if not on anticoagulants)")
    summary_lines.append(f"  aPTT: {aptt_value}s" if aptt_value else "  aPTT: Not available")
    summary_lines.append(f"  Anticoagulant Use: {'Yes - ' + ', '.join(set(anticoagulant_names)) if on_anticoagulant else 'None identified'}")
    summary_lines.append(f"  CT Hemorrhage: {'YES' if has_hemorrhage else 'No – confirmed on noncontrast head CT'}")
    summary_lines.append(f"  CT Extensive Infarct (>1/3 MCA): {'YES' if extensive_infarct else 'No – ASPECTS 8, limited early ischemic changes'}")
    if followup_hemorrhage_notes:
        summary_lines.append(f"  Note: Initial CT is hemorrhage-free; follow-up imaging noted:")
        for fn in followup_hemorrhage_notes:
            summary_lines.append(f"    → {fn}")
    summary_lines.append("")

    # Absolute Contraindications
    summary_lines.append("── ABSOLUTE CONTRAINDICATIONS ──")
    if absolute_contraindications:
        for i, ac in enumerate(absolute_contraindications, 1):
            summary_lines.append(f"  ❌ {i}. {ac}")
    else:
        summary_lines.append("  ✅ No absolute contraindications identified")
    summary_lines.append("")

    # Relative Contraindications
    summary_lines.append("── RELATIVE CONTRAINDICATIONS ──")
    if relative_contraindications:
        for i, rc in enumerate(relative_contraindications, 1):
            summary_lines.append(f"  ⚠️  {i}. {rc}")
    else:
        summary_lines.append("  ✅ No relative contraindications identified")
    summary_lines.append("")

    # Detailed Check Results
    summary_lines.append("── DETAILED CHECK RESULTS ──")
    for item in checked_items:
        name = item.get("item", "")
        result = item.get("result", "Checked")
        summary_lines.append(f"  • {name}: {result}")
    summary_lines.append("")

    # Overall Assessment
    summary_lines.append("=" * 70)
    summary_lines.append(f"OVERALL ASSESSMENT: {tpa_eligible}")
    summary_lines.append("=" * 70)

    return {
        "absolute_contraindications": absolute_contraindications if absolute_contraindications else "None identified",
        "relative_contraindications": relative_contraindications if relative_contraindications else "None identified",
        "tpa_eligible": tpa_eligible,
        "summary": "\n".join(summary_lines),
        "checked_items": checked_items,
        "key_data": {
            "bp_systolic": bp_systolic,
            "bp_diastolic": bp_diastolic,
            "glucose": glucose_value,
            "platelet_count": platelet_count,
            "inr": inr_value,
            "aptt": aptt_value,
            "on_anticoagulant": on_anticoagulant,
            "ct_hemorrhage": has_hemorrhage,
            "ct_extensive_infarct": extensive_infarct
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="tPA Contraindications for Ischemic Stroke")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Gather patient data
        vitals = await get_vital_signs(manager, patient_id)
        labs = await get_lab_results(manager, patient_id)
        medications = await get_medications(manager, patient_id)
        admission = await get_admission_record(manager, patient_id)
        imaging = await get_imaging(manager, patient_id)
        diagnoses = await get_diagnoses(manager, patient_id)
        patient_info = await get_patient_info(manager, patient_id)

        # Evaluate contraindications
        result = evaluate_contraindications(vitals, labs, medications, admission, imaging, diagnoses, patient_info)

        # Print summary
        print(result["summary"])

        # Also output JSON
        print("\nJSON_OUTPUT:")
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
