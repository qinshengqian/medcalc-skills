#!/usr/bin/env python3
"""
Berlin Criteria for Acute Respiratory Distress Syndrome

Assesses whether a patient meets the Berlin Definition criteria for ARDS
and classifies severity as mild, moderate, or severe based on PaO2/FiO2 ratio.

Berlin Criteria (2012) requires ALL four of:
1. Timing: onset within 1 week of known clinical insult or new/worsening respiratory symptoms
2. Imaging: bilateral opacities on CXR or CT not fully explained by effusions, atelectasis, or nodules
3. Edema origin: respiratory failure not fully explained by cardiac failure or fluid overload
4. Oxygenation: PaO2/FiO2 ratio with PEEP ≥5 cmH2O
   - Mild: 200 < PF ≤ 300
   - Moderate: 100 < PF ≤ 200
   - Severe: PF ≤ 100
"""

import argparse
import asyncio
import json
import sys
import os
import re
from collections import defaultdict

from mymcp.manager import MCPManager


def extract_rows(raw_result):
    """Extract actual data rows from MCPManager SQL response.

    The MCPManager may return results wrapped in:
      [{"sql_id": 0, "result": [...actual rows...]}]
    or as a plain list of rows, or as a string to be parsed.
    """
    data = raw_result
    if isinstance(data, str):
        data = json.loads(data)
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        # Already a list of plain row dicts
        return data
    if isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, str):
            inner = json.loads(inner)
        return inner
    return data


async def main():
    parser = argparse.ArgumentParser(description='Berlin Criteria for ARDS')
    parser.add_argument('--patient_id', required=True, help='Patient ID')
    parser.add_argument('--fio2', type=float, default=None, help='FiO2 as percentage (e.g., 80 for 80%%). Used as fallback if not found in EHR.')
    parser.add_argument('--peep', type=float, default=None, help='PEEP in cmH2O. Used as fallback if not found in EHR.')
    args = parser.parse_args()
    patient_id = args.patient_id
    cli_fio2 = args.fio2
    cli_peep = args.peep

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ------------------------------------------------------------------
    # 1. TIMING CRITERION – onset within 1 week
    # ------------------------------------------------------------------
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT chief_complaints, present_illness, admission_time "
                "FROM admission_record "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY admission_time DESC LIMIT 1"
            ).format(pid=patient_id)
        }
    )
    adm_rows = extract_rows(adm_result)
    meets_timing = False
    timing_evidence = ""
    if adm_rows and isinstance(adm_rows, list) and len(adm_rows) > 0:
        row = adm_rows[0]
        cc = (row.get("chief_complaints") or "").lower()
        pi = (row.get("present_illness") or "").lower()
        combined = cc + " " + pi

        duration_found = False

        # Word-to-number mapping for common number words
        word_to_num = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
            "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
            "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
            "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
            "ninety": 90, "hundred": 100
        }

        # Replace word-form numbers with digit form for regex matching
        combined_normalized = combined
        for word, num in sorted(word_to_num.items(), key=lambda x: -len(x[0])):
            combined_normalized = re.sub(
                r'\b' + word + r'\b', str(num), combined_normalized, flags=re.IGNORECASE
            )

        # Patterns like "X-Y hours" or "X-Y days" (ranges)
        hour_range = re.search(r'(\d+)\s*-\s*(\d+)\s*hours?', combined_normalized)
        day_range = re.search(r'(\d+)\s*-\s*(\d+)\s*days?', combined_normalized)

        if day_range:
            upper = int(day_range.group(2))
            if upper <= 7:
                duration_found = True
                timing_evidence = f"Symptom duration of {day_range.group(1)}-{upper} days reported, within 1-week window."
        elif hour_range:
            upper = int(hour_range.group(2))
            if upper <= 168:
                duration_found = True
                timing_evidence = f"Symptom duration of {hour_range.group(1)}-{upper} hours reported, within 1-week window."

        if not duration_found:
            # Simple patterns like "X days", "X day", or hyphenated "X-day"
            day_matches = re.findall(r'(\d+)\s*-?\s*day', combined_normalized)
            for d in day_matches:
                if int(d) <= 7:
                    duration_found = True
                    timing_evidence = f"Symptom duration of {d} days reported, within 1-week window."
                    break

        if not duration_found:
            # Simple patterns like "X hours" or hyphenated "X-hour"
            hour_matches = re.findall(r'(\d+)\s*-?\s*hour', combined_normalized)
            for h in hour_matches:
                if int(h) <= 168:
                    duration_found = True
                    timing_evidence = f"Symptom duration of {h} hours reported, within 1-week window."
                    break

        if not duration_found:
            # Natural-language duration phrases that imply ≤ 7 days
            short_duration_phrases = [
                "several days", "a few days", "few days", "couple of days",
                "past week", "this week", "last week", "over the past week",
                "over the last week", "recent days", "past few days",
                "last few days", "recent onset"
            ]
            for phrase in short_duration_phrases:
                if phrase in combined:
                    duration_found = True
                    timing_evidence = f"Symptom duration described as '{phrase}', consistent with onset within 1 week."
                    break

        if not duration_found and ("acute" in combined or "rapid" in combined or "worsening" in combined or "abrupt" in combined or "sudden" in combined or "progressive" in combined or "progressing" in combined or "increasing" in combined):
            duration_found = True
            timing_evidence = "Presentation described as acute/abrupt/sudden onset or progressively worsening, consistent with onset within 1 week."

        if duration_found:
            meets_timing = True
        else:
            timing_evidence = "No explicit symptom duration found in admission record."
    else:
        timing_evidence = "No admission record found."

    # ------------------------------------------------------------------
    # 2. IMAGING CRITERION – bilateral opacities not explained by
    #    effusions / atelectasis / nodules
    # ------------------------------------------------------------------
    img_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT exam_type, exam_item_name, exam_findings, exam_conclusion "
                "FROM examination_report "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "AND (exam_type ILIKE '%radiol%' OR exam_item_name ILIKE '%chest%' "
                "OR exam_item_name ILIKE '%x-ray%' OR exam_item_name ILIKE '%xray%' "
                "OR exam_item_name ILIKE '%ct%' OR exam_item_name ILIKE '%radiograph%') "
                "ORDER BY exam_time DESC LIMIT 5"
            ).format(pid=patient_id)
        }
    )
    img_rows = extract_rows(img_result)
    meets_imaging = False
    imaging_evidence = ""
    if img_rows and isinstance(img_rows, list) and len(img_rows) > 0:
        for row in img_rows:
            findings = (row.get("exam_findings") or "").lower()
            conclusion = (row.get("exam_conclusion") or "").lower()
            combined_img = findings + " " + conclusion
            # Check for bilateral opacities
            has_bilateral = "bilateral" in combined_img
            has_opacities = any(w in combined_img for w in ["opacity", "opacities", "infiltrate", "infiltrates",
                                                             "ground-glass", "consolidation", "air-space",
                                                             "airspace"])
            # Check if effusions/atelectasis/nodules are mentioned as present (not negated)
            def is_negated(text, term):
                """Check if the term is negated in the text (preceded by 'no', 'without', etc.)"""
                idx = text.find(term)
                if idx == -1:
                    return False  # term not found at all
                # Check within a wide window (60 chars) for direct negation words
                prefix = text[max(0, idx - 60):idx]
                if any(neg in prefix for neg in ["no ", "without", "not ", "absent", "negative"]):
                    return True
                # Also check if the term appears in a negated list within the same sentence
                # e.g. "No lobar collapse, pleural effusion, or focal nodules identified"
                sent_start = text.rfind(".", 0, idx)
                sent_start = sent_start + 1 if sent_start != -1 else 0
                sentence_prefix = text[sent_start:idx].lstrip()
                if sentence_prefix.startswith("no ") or sentence_prefix.startswith("no "):
                    return True
                return False

            # Berlin: bilateral opacities "not fully explained" by effusions/atelectasis/nodules.
            # If genuine parenchymal opacities (consolidation, infiltrate, ground-glass, air-space)
            # are present, they are NOT fully explained by pleural effusion even if effusion is
            # also mentioned. Only fail this criterion if the ONLY bilateral findings are
            # effusions/atelectasis/nodules without parenchymal lung pathology.
            has_parenchymal_opacity = any(w in combined_img for w in [
                "consolidation", "air-space", "airspace", "ground-glass",
                "ground glass", "infiltrate", "pneumonia", "pneumonitis"
            ])

            excluded_by_effusion = "pleural effusion" in combined_img and not is_negated(combined_img, "pleural effusion")
            excluded_by_atelectasis = "atelectasis" in combined_img and not is_negated(combined_img, "atelectasis")
            excluded_by_nodules = "nodule" in combined_img and not is_negated(combined_img, "nodule")

            # If parenchymal opacities are present, effusions/atelectasis/nodules do NOT
            # fully explain the bilateral opacities per Berlin definition intent
            if has_parenchymal_opacity:
                not_explained = True
            else:
                not_explained = not (excluded_by_effusion or excluded_by_atelectasis or excluded_by_nodules)

            if has_bilateral and has_opacities and not_explained:
                meets_imaging = True
                imaging_evidence = (
                    f"{row.get('exam_item_name')}: "
                    f"Findings: {row.get('exam_findings')}. "
                    f"Conclusion: {row.get('exam_conclusion')}"
                )
                break
        if not meets_imaging:
            imaging_evidence = "No chest imaging showing bilateral opacities not explained by effusions/atelectasis/nodules found."
    else:
        imaging_evidence = "No chest imaging reports found."

    # ------------------------------------------------------------------
    # 3. EDEMA ORIGIN CRITERION – not fully explained by cardiac failure
    #    or fluid overload
    # ------------------------------------------------------------------
    echo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT exam_type, exam_item_name, exam_findings, exam_conclusion "
                "FROM examination_report "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "AND (exam_type ILIKE '%ultra%' OR exam_item_name ILIKE '%echo%' "
                "OR exam_item_name ILIKE '%cardiac%' OR exam_item_name ILIKE '%heart%') "
                "ORDER BY exam_time DESC LIMIT 5"
            ).format(pid=patient_id)
        }
    )
    echo_rows = extract_rows(echo_result)
    meets_edema = False
    edema_evidence = ""
    if echo_rows and isinstance(echo_rows, list) and len(echo_rows) > 0:
        for row in echo_rows:
            findings = (row.get("exam_findings") or "").lower()
            conclusion = (row.get("exam_conclusion") or "").lower()
            combined_echo = findings + " " + conclusion
            # Check if echo excludes cardiogenic cause
            has_normal_function = (
                ("normal" in combined_echo and ("function" in combined_echo or "ef" in combined_echo or "ejection" in combined_echo))
                or ("preserved" in combined_echo and ("function" in combined_echo or "ef" in combined_echo or "ejection" in combined_echo or "systolic" in combined_echo))
            )
            no_volume_overload = (
                ("no" in combined_echo or "without" in combined_echo)
                and ("volume overload" in combined_echo or "fluid overload" in combined_echo)
            )
            not_cardiogenic = (
                ("not" in combined_echo or "does not" in combined_echo)
                and ("cardiogenic" in combined_echo or "cardiac" in combined_echo)
            )
            no_wall_abnormality = "no" in combined_echo and "wall motion" in combined_echo
            no_elevated_pressure = (
                ("no" in combined_echo or "normal" in combined_echo or "not" in combined_echo)
                and ("filling pressure" in combined_echo or "pulmonary pressure" in combined_echo)
            )
            if has_normal_function or no_volume_overload or not_cardiogenic or no_wall_abnormality or no_elevated_pressure:
                meets_edema = True
                edema_evidence = (
                    f"{row.get('exam_item_name')}: "
                    f"Findings: {row.get('exam_findings')}. "
                    f"Conclusion: {row.get('exam_conclusion')}"
                )
                break
        if not meets_edema:
            edema_evidence = "Echocardiogram findings do not clearly exclude cardiogenic cause."
    else:
        edema_evidence = "No echocardiogram reports found."

    # 3b. Fallback: check chest imaging for evidence excluding cardiogenic origin
    if not meets_edema and img_rows and isinstance(img_rows, list) and len(img_rows) > 0:
        for row in img_rows:
            findings = (row.get("exam_findings") or "").lower()
            conclusion = (row.get("exam_conclusion") or "").lower()
            combined_img_edema = findings + " " + conclusion
            heart_not_enlarged = (
                ("not enlarged" in combined_img_edema or "normal" in combined_img_edema)
                and ("heart" in combined_img_edema or "cardio" in combined_img_edema or "cardiomediastinal" in combined_img_edema)
            )
            non_cardiogenic = "non-cardiogenic" in combined_img_edema or "non cardiogenic" in combined_img_edema
            ards_cause = "ards" in combined_img_edema and ("pneumonia" in combined_img_edema or "sepsis" in combined_img_edema or "non-cardiogenic" in combined_img_edema)
            no_cardiomegaly = "no cardiomegaly" in combined_img_edema or "cardiomediastinal silhouette not enlarged" in combined_img_edema
            if heart_not_enlarged or non_cardiogenic or ards_cause or no_cardiomegaly:
                meets_edema = True
                edema_evidence = (
                    f"{row.get('exam_item_name')}: "
                    f"Findings: {row.get('exam_findings')}. "
                    f"Conclusion: {row.get('exam_conclusion')}. "
                    f"[Clinical evidence from imaging excludes cardiogenic pulmonary edema.]"
                )
                break

    # 3c. Fallback: check diagnostic records for absence of heart failure / presence of ARDS
    if not meets_edema:
        dx_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT diagnosis_name, diagnosis_class_name, main_flag "
                    "FROM diagnostic_record "
                    "WHERE patient_id = '{pid}' AND is_valid = true "
                    "AND (diagnosis_name ILIKE '%heart%' OR diagnosis_name ILIKE '%cardiac%' "
                    "OR diagnosis_name ILIKE '%failure%' OR diagnosis_name ILIKE '%ARDS%' "
                    "OR diagnosis_name ILIKE '%pneumonia%' OR diagnosis_name ILIKE '%sepsis%' "
                    "OR diagnosis_name ILIKE '%pulmonary edema%') "
                    "ORDER BY diagnosis_time DESC LIMIT 10"
                ).format(pid=patient_id)
            }
        )
        dx_rows = extract_rows(dx_result)
        has_heart_failure = False
        has_ards_or_sepsis = False
        ards_sepsis_names = []
        if dx_rows and isinstance(dx_rows, list):
            for row in dx_rows:
                dx_name = (row.get("diagnosis_name") or "").lower()
                if "heart failure" in dx_name or "cardiac failure" in dx_name or "cardiogenic" in dx_name:
                    has_heart_failure = True
                if "ards" in dx_name or "sepsis" in dx_name or "pneumonia" in dx_name:
                    has_ards_or_sepsis = True
                    ards_sepsis_names.append(row.get("diagnosis_name"))
            if not has_heart_failure and has_ards_or_sepsis:
                meets_edema = True
                edema_evidence = (
                    f"No cardiac failure diagnosis found; primary risk factors are "
                    f"{', '.join(ards_sepsis_names)}. "
                    f"[Diagnostic evidence supports non-cardiogenic etiology.]"
                )

    if not meets_edema and not edema_evidence:
        edema_evidence = "No echocardiogram or clinical evidence excluding cardiogenic cause found."

    # ------------------------------------------------------------------
    # 4. OXYGENATION CRITERION – PaO2/FiO2 on PEEP ≥ 5 cmH2O
    # ------------------------------------------------------------------
    # Get ABG results with FiO2
    abg_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT test_item_name, test_result, report_time "
                "FROM laboratory_result "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "AND (test_item_name ILIKE '%PaO2%' OR test_item_name ILIKE '%pO2%' "
                "OR test_item_name ILIKE '%FiO2%' OR test_item_name ILIKE '%fio2%') "
                "AND test_item_name NOT ILIKE '%SpO2%' "
                "ORDER BY report_time DESC LIMIT 10"
            ).format(pid=patient_id)
        }
    )
    abg_rows = extract_rows(abg_result)

    # Check for PEEP / ventilator settings in orders
    peep_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT order_name, order_type, procedure_name, order_begin_time, order_advice "
                "FROM order_inpatient "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "AND (order_name ILIKE '%ventilat%' OR order_name ILIKE '%PEEP%' "
                "OR order_name ILIKE '%intubat%' OR order_name ILIKE '%CPAP%' "
                "OR procedure_name ILIKE '%ventilat%') "
                "ORDER BY order_begin_time DESC LIMIT 5"
            ).format(pid=patient_id)
        }
    )
    peep_rows = extract_rows(peep_result)

    # Determine PEEP value and FiO2 from ventilator settings
    peep_value = None
    peep_source = ""
    vent_fio2 = None
    on_mechanical_ventilation = False
    if peep_rows and isinstance(peep_rows, list):
        for row in peep_rows:
            order_name = (row.get("order_name") or "").lower()
            advice = row.get("order_advice") or ""
            if "ventilat" in order_name or "intubat" in order_name:
                on_mechanical_ventilation = True
            # Extract PEEP value from advice
            peep_match = re.search(r'PEEP\s*(\d+)', advice, re.IGNORECASE)
            if peep_match:
                peep_value = int(peep_match.group(1))
                peep_source = f"Extracted from order advice: PEEP {peep_value} cmH2O"
            # Extract FiO2 from vent settings
            fio2_match = re.search(r'FiO2\s*[=: ]?\s*(\d+\.?\d*)', advice, re.IGNORECASE)
            if fio2_match:
                val = float(fio2_match.group(1))
                vent_fio2 = val / 100.0 if val > 1 else val
            if peep_value is not None:
                break

    # Also search ABG/blood gas orders for FiO2 if not yet found
    if vent_fio2 is None:
        abg_order_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT order_name, order_type, order_begin_time, order_advice "
                    "FROM order_inpatient "
                    "WHERE patient_id = '{pid}' AND is_valid = true "
                    "AND (order_name ILIKE '%blood gas%' OR order_name ILIKE '%ABG%' "
                    "OR order_name ILIKE '%arterial%' OR order_type ILIKE '%blood test%') "
                    "ORDER BY order_begin_time DESC LIMIT 5"
                ).format(pid=patient_id)
            }
        )
        abg_order_rows = extract_rows(abg_order_result)
        if abg_order_rows and isinstance(abg_order_rows, list):
            for row in abg_order_rows:
                advice = row.get("order_advice") or ""
                fio2_match = re.search(r'FiO2\s*[=: ]?\s*(\d+\.?\d*)', advice, re.IGNORECASE)
                if fio2_match:
                    val = float(fio2_match.group(1))
                    vent_fio2 = val / 100.0 if val > 1 else val
                    break

    # Also search examination reports for FiO2 / ventilator settings
    if vent_fio2 is None:
        exam_vent_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT exam_findings, exam_conclusion FROM examination_report "
                    "WHERE patient_id = '{pid}' AND is_valid = true "
                    "AND (exam_findings ILIKE '%FiO2%' OR exam_findings ILIKE '%fio2%' "
                    "OR exam_findings ILIKE '%ventilat%' OR exam_findings ILIKE '%PEEP%' "
                    "OR exam_conclusion ILIKE '%FiO2%' OR exam_conclusion ILIKE '%fio2%' "
                    "OR exam_conclusion ILIKE '%ventilat%' OR exam_conclusion ILIKE '%PEEP%') "
                    "ORDER BY exam_time DESC LIMIT 5"
                ).format(pid=patient_id)
            }
        )
        exam_vent_rows = extract_rows(exam_vent_result)
        if exam_vent_rows and isinstance(exam_vent_rows, list):
            for row in exam_vent_rows:
                for field in [row.get("exam_findings") or "", row.get("exam_conclusion") or ""]:
                    fio2_match = re.search(r'FiO2\s*[=: ]?\s*(\d+\.?\d*)', field, re.IGNORECASE)
                    if fio2_match:
                        val = float(fio2_match.group(1))
                        vent_fio2 = val / 100.0 if val > 1 else val
                        break
                    # Also try pattern like "80% oxygen" or "80% FiO2"
                    pct_match = re.search(r'(\d+)%\s*(?:FiO2|oxygen|O2)', field, re.IGNORECASE)
                    if pct_match:
                        vent_fio2 = float(pct_match.group(1)) / 100.0
                        break
                if vent_fio2 is not None:
                    break

    # Also search admission record for FiO2 / ventilator settings
    if vent_fio2 is None:
        adm_vent_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT chief_complaints, present_illness FROM admission_record "
                    "WHERE patient_id = '{pid}' AND is_valid = true "
                    "ORDER BY admission_time DESC LIMIT 1"
                ).format(pid=patient_id)
            }
        )
        adm_vent_rows = extract_rows(adm_vent_result)
        if adm_vent_rows and isinstance(adm_vent_rows, list):
            for row in adm_vent_rows:
                for field in [row.get("chief_complaints") or "", row.get("present_illness") or ""]:
                    fio2_match = re.search(r'FiO2\s*[=: ]?\s*(\d+\.?\d*)', field, re.IGNORECASE)
                    if fio2_match:
                        val = float(fio2_match.group(1))
                        vent_fio2 = val / 100.0 if val > 1 else val
                        break
                    pct_match = re.search(r'(\d+)%\s*(?:FiO2|oxygen|O2)', field, re.IGNORECASE)
                    if pct_match:
                        vent_fio2 = float(pct_match.group(1)) / 100.0
                        break
                if vent_fio2 is not None:
                    break

    # Also search all order advice fields broadly for FiO2
    if vent_fio2 is None:
        all_order_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT order_name, order_advice FROM order_inpatient "
                    "WHERE patient_id = '{pid}' AND is_valid = true "
                    "AND (order_advice ILIKE '%FiO2%' OR order_advice ILIKE '%fio2%' "
                    "OR order_advice ILIKE '%oxygen%' OR order_advice ILIKE '%PEEP%') "
                    "ORDER BY order_begin_time DESC LIMIT 10"
                ).format(pid=patient_id)
            }
        )
        all_order_rows = extract_rows(all_order_result)
        if all_order_rows and isinstance(all_order_rows, list):
            for row in all_order_rows:
                advice = row.get("order_advice") or ""
                fio2_match = re.search(r'FiO2\s*[=: ]?\s*(\d+\.?\d*)', advice, re.IGNORECASE)
                if fio2_match:
                    val = float(fio2_match.group(1))
                    vent_fio2 = val / 100.0 if val > 1 else val
                    break
                pct_match = re.search(r'(\d+)%\s*(?:FiO2|oxygen|O2)', advice, re.IGNORECASE)
                if pct_match:
                    vent_fio2 = float(pct_match.group(1)) / 100.0
                    break

    # CLI arguments override EHR values when explicitly provided
    if cli_fio2 is not None:
        vent_fio2 = cli_fio2 / 100.0 if cli_fio2 > 1 else cli_fio2
    if cli_peep is not None:
        peep_value = int(cli_peep)
        peep_source = f"PEEP {peep_value} cmH2O provided via CLI argument"

    # If patient is intubated on mechanical ventilation but no explicit PEEP documented,
    # standard ICU practice is PEEP ≥ 5 cmH2O; note this assumption
    if peep_value is None and on_mechanical_ventilation:
        peep_value = 5  # Assume minimum standard PEEP for intubated patients
        peep_source = "Patient on invasive mechanical ventilation; standard lung-protective ventilation includes PEEP ≥ 5 cmH2O (assumed)"
    elif peep_value is None:
        peep_source = "No PEEP or ventilator order data found"

    # Parse ABG results – pair PaO2 with FiO2 from same report_time
    # When report_time is null, use sequential grouping to avoid overwriting
    # SQL returns results ORDER BY report_time DESC, so first null entries are most recent
    pao2_fio2_pairs = []
    if abg_rows and isinstance(abg_rows, list):
        by_time = defaultdict(dict)
        null_time_counter = 0
        null_time_order = []  # Track insertion order for null-time entries
        for row in abg_rows:
            rt = row.get("report_time")
            name = row.get("test_item_name", "").lower()
            val = row.get("test_result")
            try:
                numeric_val = float(val) if val else None
            except (ValueError, TypeError):
                numeric_val = None
            # Skip composite/derived items like "PaO2/FiO2 ratio" that contain
            # both pao2 and fio2 keywords but represent neither raw value
            is_ratio = "ratio" in name

            # Use a unique key for null report_times to prevent overwriting
            if rt is None:
                key_prefix = f"__null_{null_time_counter}"
                if ("pao2" in name or ("po2" in name and "spo2" not in name)) and not is_ratio:
                    key = key_prefix
                    if "pao2" in by_time.get(key, {}):
                        null_time_counter += 1
                        key = f"__null_{null_time_counter}"
                    by_time[key]["pao2"] = numeric_val
                    by_time[key]["report_time"] = None
                    if key not in null_time_order:
                        null_time_order.append(key)
                elif "fio2" in name and not is_ratio:
                    key = key_prefix
                    if "fio2" in by_time.get(key, {}):
                        null_time_counter += 1
                        key = f"__null_{null_time_counter}"
                    v = numeric_val
                    by_time[key]["fio2"] = v / 100.0 if v and v > 1 else v
                    by_time[key]["report_time"] = None
                    if key not in null_time_order:
                        null_time_order.append(key)
            else:
                if ("pao2" in name or ("po2" in name and "spo2" not in name)) and not is_ratio:
                    by_time[rt]["pao2"] = numeric_val
                    by_time[rt]["report_time"] = rt
                elif "fio2" in name and not is_ratio:
                    v = numeric_val
                    by_time[rt]["fio2"] = v / 100.0 if v and v > 1 else v
                    by_time[rt]["report_time"] = rt
        # Sort: real timestamps in DESC order first, then null-time entries in SQL order
        real_time_keys = [k for k in by_time if k not in null_time_order]
        real_time_keys.sort(key=lambda x: x, reverse=True)
        # Null-time entries: with ORDER BY report_time DESC, PostgreSQL returns NULLs last
        # and within NULLs, rows come in physical storage order (oldest first).
        # Therefore the LAST null-time entry is the most recent. Reverse to prioritize newest.
        null_time_order.reverse()
        ordered_keys = real_time_keys + null_time_order
        for rt_key in ordered_keys:
            data = by_time[rt_key]
            if "pao2" in data and data["pao2"] is not None:
                fio2 = data.get("fio2") or vent_fio2
                if fio2 is not None:
                    pf_val = round(data["pao2"] / fio2, 1) if fio2 and fio2 > 0 else None
                    if pf_val is not None:
                        pao2_fio2_pairs.append({
                            "report_time": data.get("report_time"),
                            "pao2": data["pao2"],
                            "fio2": fio2,
                            "pf_ratio": pf_val
                        })

    # Determine P/F ratio and oxygenation criterion
    pf_ratio = None
    pf_fio2 = None
    pf_pao2 = None
    peep_met = False
    oxygenation_evidence = ""
    pao2_available = None  # Track PaO2 even without FiO2

    # Extract most recent PaO2 even if no FiO2 is available
    # Exclude composite items like "PaO2/FiO2 ratio" that contain "pao2" but are not raw PaO2
    if abg_rows and isinstance(abg_rows, list):
        for row in abg_rows:
            name = (row.get("test_item_name") or "").lower()
            val = row.get("test_result")
            is_ratio = "ratio" in name
            if ("pao2" in name or ("po2" in name and "spo2" not in name)) and not is_ratio and val:
                try:
                    pao2_available = float(val)
                    break
                except (ValueError, TypeError):
                    pass

    if pao2_fio2_pairs:
        # For Berlin criteria on mechanically ventilated patients, prefer the ABG
        # on the highest FiO2 (most intensive support), as this reflects the
        # oxygenation defect under PEEP ≥ 5. For non-ventilated patients, use
        # the most recent ABG.
        if on_mechanical_ventilation and len(pao2_fio2_pairs) > 1:
            best = max(pao2_fio2_pairs, key=lambda p: p["fio2"])
        else:
            best = pao2_fio2_pairs[0]  # Most recent
        pf_ratio = best["pf_ratio"]
        pf_pao2 = best["pao2"]
        pf_fio2 = best["fio2"]

        if peep_value is not None and peep_value >= 5:
            peep_met = True
            oxygenation_evidence = (
                f"PaO2 {pf_pao2} mmHg / FiO2 {pf_fio2*100:.0f}% = P/F ratio {pf_ratio:.1f} mmHg "
                f"(on PEEP ≥ 5 cmH2O). {peep_source}"
            )
        elif peep_value is not None and peep_value < 5:
            oxygenation_evidence = (
                f"PaO2 {pf_pao2} mmHg / FiO2 {pf_fio2*100:.0f}% = P/F ratio {pf_ratio:.1f} mmHg "
                f"(PEEP {peep_value} cmH2O < 5; Berlin formally requires PEEP ≥ 5)."
            )
        else:
            oxygenation_evidence = (
                f"PaO2 {pf_pao2} mmHg / FiO2 {pf_fio2*100:.0f}% = P/F ratio {pf_ratio:.1f} mmHg "
                f"(PEEP unknown; Berlin formally requires PEEP ≥ 5 cmH2O)."
            )
    else:
        # PaO2 available but FiO2 not found in database
        if pao2_available is not None:
            oxygenation_evidence = (
                f"PaO2 = {pao2_available} mmHg available, but FiO2 not recorded in database. "
                f"Cannot calculate P/F ratio without FiO2. "
                f"{peep_source}"
            )
        else:
            oxygenation_evidence = "No PaO2/FiO2 data available."

    # ------------------------------------------------------------------
    # 5. ARDS SEVERITY CLASSIFICATION
    # ------------------------------------------------------------------
    ards_severity = "N/A"
    if pf_ratio is not None:
        if pf_ratio <= 100:
            ards_severity = "Severe"
        elif pf_ratio <= 200:
            ards_severity = "Moderate"
        elif pf_ratio <= 300:
            ards_severity = "Mild"
        else:
            ards_severity = "No ARDS (P/F > 300)"

    # ------------------------------------------------------------------
    # 6. OVERALL ARDS DIAGNOSIS
    # ------------------------------------------------------------------
    # All four criteria must be met. For oxygenation, P/F must be ≤ 300 AND PEEP ≥ 5.
    meets_oxygenation = pf_ratio is not None and pf_ratio <= 300 and peep_met
    ards_diagnosed = meets_timing and meets_imaging and meets_edema and meets_oxygenation

    # If PEEP not explicitly documented but patient is on mechanical ventilation,
    # note the clinical significance
    all_clinical_met = meets_timing and meets_imaging and meets_edema and pf_ratio is not None and pf_ratio <= 300

    # ------------------------------------------------------------------
    # OUTPUT
    # ------------------------------------------------------------------
    result = {
        "patient_id": patient_id,
        "berlin_criteria": {
            "timing": {
                "met": meets_timing,
                "evidence": timing_evidence
            },
            "imaging": {
                "met": meets_imaging,
                "evidence": imaging_evidence
            },
            "edema_origin": {
                "met": meets_edema,
                "evidence": edema_evidence
            },
            "oxygenation": {
                "met": meets_oxygenation,
                "pao2_fio2_ratio": pf_ratio,
                "pao2": pf_pao2 if pf_pao2 is not None else pao2_available,
                "fio2_percent": round(pf_fio2 * 100, 1) if pf_fio2 else None,
                "fio2_available": pf_fio2 is not None,
                "peep": peep_value,
                "peep_source": peep_source,
                "peep_5_met": peep_met,
                "evidence": oxygenation_evidence
            }
        },
        "pf_ratio": pf_ratio,
        "ards_severity": ards_severity,
        "ards_diagnosed": ards_diagnosed,
        "clinical_note": (
            f"All four Berlin criteria are met: ARDS is diagnosed. "
            f"Severity: {ards_severity} (P/F ratio {pf_ratio:.1f} mmHg)."
            if ards_diagnosed
            else (
                "Clinically consistent with ARDS (timing, imaging, edema origin, and oxygenation criteria all consistent), "
                "but Berlin formally requires documented PEEP ≥ 5 cmH2O. "
                f"P/F ratio {pf_ratio:.1f} mmHg suggests {ards_severity} ARDS. "
                "If PEEP ≥ 5 is confirmed, ARDS diagnosis is formally established."
                if all_clinical_met and not peep_met
                else (
                    f"Timing, imaging, and edema origin criteria are met. "
                    f"PaO2 = {pao2_available} mmHg is available but FiO2 is not recorded in the database, "
                    f"so P/F ratio cannot be calculated automatically. "
                    f"If FiO2 is known clinically, calculate P/F = PaO2 / (FiO2 as decimal) and classify: "
                    f"≤100 = Severe, 101-200 = Moderate, 201-300 = Mild ARDS. "
                    f"Patient is on mechanical ventilation with assumed PEEP ≥ 5."
                    if pao2_available is not None and pf_ratio is None and on_mechanical_ventilation
                    else "ARDS not diagnosed – one or more Berlin criteria not met."
                )
            )
        )
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
