#!/usr/bin/env python3
"""
Philadelphia Criteria in Febrile Infants Calculator

Identifies febrile infants aged 29-56 days who are at low risk for
serious bacterial infection (SBI) using the Philadelphia Criteria.

Reference:
    Baker M.D., Bell L.M., Avner J.R.
    Outpatient management without antibiotics of fever in selected infants.
    New England Journal of Medicine 1993; 329(20):1437-41.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP SQL query result and return list of row dicts."""
    if result is None:
        return []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            # Not JSON - likely a message like "Query executed successfully. No results returned."
            return []
    else:
        parsed = result

    # Handle the MCP response format: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                # Could be "Query executed successfully. No results returned."
                return []
            return []
        # Already a list of row dicts
        return parsed
    if isinstance(parsed, list) and len(parsed) == 0:
        return []
    return []


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR tables."""

    # --- Patient demographics ---
    patient_result = await manager.execute(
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
    patient_rows = parse_mcp_result(patient_result)
    if not patient_rows:
        print(f"ERROR: No patient found with ID {patient_id}")
        sys.exit(1)
    patient_info = patient_rows[0]

    # --- Vital signs (temperature at ED visit) ---
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_id, temperature, heart_rate, breathe, dept_name,
                   after_delivery_days
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            """
        },
    )
    vitals_rows = parse_mcp_result(vitals_result)

    # Identify the ED visit vital sign (after_delivery_days >= 29)
    ed_vital = None
    birth_vital = None
    for v in vitals_rows:
        after_delivery = v.get("after_delivery_days")
        if after_delivery is not None and int(after_delivery) >= 29:
            ed_vital = v
        elif after_delivery is not None and int(after_delivery) == 0:
            birth_vital = v
    # Fallback: use the highest temperature as ED visit
    if ed_vital is None and vitals_rows:
        ed_vital = max(vitals_rows, key=lambda x: float(x.get("temperature", 0) or 0))

    # --- Laboratory results ---
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_id, report_id, test_item_name, test_result, unit,
                   abnormal_flag, sample_name, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        },
    )
    labs_rows = parse_mcp_result(labs_result)

    # --- Diagnostic records ---
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_id, diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        },
    )
    diag_rows = parse_mcp_result(diag_result)

    # --- Admission record for clinical notes ---
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, physical_examination, chief_complaints,
                   admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    admit_rows = parse_mcp_result(admit_result)

    # --- Examination reports (CXR etc.) ---
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT visit_id, exam_type, exam_item_name, exam_findings,
                   exam_conclusion, exam_abnormal_flag
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        },
    )
    exam_rows = parse_mcp_result(exam_result)

    return {
        "patient_info": patient_info,
        "vitals": vitals_rows,
        "ed_vital": ed_vital,
        "birth_vital": birth_vital,
        "labs": labs_rows,
        "diagnoses": diag_rows,
        "admission": admit_rows[0] if admit_rows else None,
        "exams": exam_rows if exam_rows else [],
    }


def extract_lab_value(labs: list, test_name: str, default=None):
    """Extract a lab value by test_item_name."""
    for lab in labs:
        if lab.get("test_item_name", "").lower() == test_name.lower():
            try:
                return float(lab.get("test_result", default))
            except (ValueError, TypeError):
                return lab.get("test_result", default)
    return default


def compute_philadelphia_criteria(data: dict) -> dict:
    """
    Compute Philadelphia Criteria for Febrile Infants.

    Low-risk criteria (all must be met):
      1. Age >= 29 days and < 57 days
      2. Rectal temperature >= 38.2 C in ED
      3. Well-appearing infant
      4. Reassuring examination
      5. Reassuring lab parameters:
         - WBC < 15,000/mm3
         - Band-to-Neutrophil ratio < 0.2
         - Urinalysis < 10 WBC/hpf & Gram stain negative
         - CSF < 8 WBC/mm3 & Gram stain negative
         - Chest X-ray with no infiltrate (if obtained)
         - Stool without blood / few/no fecal leukocytes (if indicated)
    """
    labs = data.get("labs", [])
    ed_vital = data.get("ed_vital") or {}
    diagnoses = data.get("diagnoses", [])
    admission = data.get("admission") or {}
    exams = data.get("exams", [])

    # ---- 1. Age ----
    after_delivery = ed_vital.get("after_delivery_days")
    if after_delivery is not None:
        age_days = int(after_delivery)
    else:
        # Try to infer from diagnosis text
        age_days = None
        for d in diagnoses:
            name = d.get("diagnosis_name", "")
            if "day" in name.lower():
                m = re.search(r'(\d+)\s*day', name)
                if m:
                    age_days = int(m.group(1))
                    break
        if age_days is None:
            age_days = 0  # unknown

    age_criteria = 29 <= age_days < 57

    # ---- 2. Fever ----
    temp_str = ed_vital.get("temperature")
    try:
        temperature_c = float(temp_str) if temp_str else 0.0
    except (ValueError, TypeError):
        temperature_c = 0.0
    fever_criteria = temperature_c >= 38.2

    # ---- 3. Well appearing ----
    # Check diagnosis text and admission notes for "well appearing"
    clinical_text = " ".join([
        d.get("diagnosis_name", "") for d in diagnoses
    ] + [
        admission.get("physical_examination", ""),
        admission.get("document_content", "")
    ]).lower()
    well_appearing = "well" in clinical_text and "appearing" in clinical_text

    # ---- 4. Reassuring examination ----
    # No focal source of infection; normal perfusion; normal activity
    # Need to handle negated phrases like "no focal source" which are reassuring
    reassuring_exam = True
    # Concerning keywords that indicate non-reassuring exam (not negated)
    concerning_patterns = [
        ("focal", ["no focal", "without focal", "no focal source", "no focal signs"]),
        ("distress", ["no distress", "without distress"]),
        ("ill-appearing", []),
        ("toxic", []),
        ("lethargic", []),
        ("poor perfusion", []),
    ]
    for keyword, negation_phrases in concerning_patterns:
        if keyword in clinical_text:
            # Check if the keyword is negated
            is_negated = any(neg in clinical_text for neg in negation_phrases)
            if not is_negated:
                reassuring_exam = False
                break

    # ---- 5a. WBC ----
    wbc = extract_lab_value(labs, "White Blood Cell Count")
    wbc_reassuring = wbc is not None and wbc < 15.0  # x10^3/uL = 15,000/mm3

    # ---- 5b. Band-to-Neutrophil ratio ----
    bands_pct = extract_lab_value(labs, "Bands")  # percentage
    anc = extract_lab_value(labs, "Absolute Neutrophil Count")  # x10^3/uL
    if bands_pct is not None and anc is not None and anc > 0:
        # Bands as fraction of total neutrophils
        band_abs = (bands_pct / 100.0) * anc
        band_neutrophil_ratio = band_abs / anc
    else:
        band_neutrophil_ratio = None
    band_ratio_reassuring = band_neutrophil_ratio is not None and band_neutrophil_ratio < 0.2

    # ---- 5c. Urinalysis ----
    ua_wbc = extract_lab_value(labs, "Urinalysis WBC")
    ua_gram = extract_lab_value(labs, "Urine Gram Stain")
    if ua_wbc is not None and ua_gram is not None:
        urinalysis_reassuring = ua_wbc < 10 and str(ua_gram).lower() in ["negative", "none", "0"]
    else:
        urinalysis_reassuring = None  # not available

    # ---- 5d. CSF ----
    csf_wbc = extract_lab_value(labs, "CSF WBC")
    csf_gram = extract_lab_value(labs, "CSF Gram Stain")
    if csf_wbc is not None and csf_gram is not None:
        csf_reassuring = csf_wbc < 8 and str(csf_gram).lower() in ["negative", "none", "0"]
    else:
        csf_reassuring = None  # not available

    # ---- 5e. Chest X-ray ----
    cxr_reassuring = None  # not available by default
    for exam in exams:
        if not isinstance(exam, dict):
            continue
        exam_type = (exam.get("exam_type") or "").lower()
        exam_item = (exam.get("exam_item_name") or "").lower()
        if "chest" in exam_type or "chest" in exam_item or "x-ray" in exam_type or "xray" in exam_type:
            conclusion = (exam.get("exam_conclusion") or "").lower()
            findings = (exam.get("exam_findings") or "").lower()
            if "no infiltrate" in conclusion or "no infiltrate" in findings or "normal" in conclusion:
                cxr_reassuring = True
            elif "infiltrate" in conclusion or "infiltrate" in findings:
                cxr_reassuring = False

    # ---- 5f. Stool ----
    stool_reassuring = None  # not available by default
    stool_blood = extract_lab_value(labs, "Stool Blood")
    stool_leukocytes = extract_lab_value(labs, "Fecal Leukocytes")
    if stool_blood is not None or stool_leukocytes is not None:
        stool_reassuring = True
        if stool_blood is not None and str(stool_blood).lower() not in ["negative", "none", "0"]:
            stool_reassuring = False
        if stool_leukocytes is not None:
            try:
                if float(stool_leukocytes) > 5:
                    stool_reassuring = False
            except (ValueError, TypeError):
                pass

    # ---- Aggregate results ----
    criteria = {
        "age_days": age_days,
        "age_criteria": age_criteria,
        "temperature_c": temperature_c,
        "fever_criteria": fever_criteria,
        "well_appearing": well_appearing,
        "reassuring_exam": reassuring_exam,
        "wbc": wbc,
        "wbc_reassuring": wbc_reassuring,
        "bands_pct": bands_pct,
        "anc": anc,
        "band_neutrophil_ratio": round(band_neutrophil_ratio, 4) if band_neutrophil_ratio is not None else None,
        "band_ratio_reassuring": band_ratio_reassuring,
        "urinalysis_reassuring": urinalysis_reassuring,
        "csf_reassuring": csf_reassuring,
        "cxr_reassuring": cxr_reassuring,
        "stool_reassuring": stool_reassuring,
    }

    # Determine if all criteria are met
    # None (missing) counts as NOT met (conservative approach)
    required_criteria = [
        ("Age 29-56 days", age_criteria),
        ("Fever >= 38.2 C", fever_criteria),
        ("Well appearing", well_appearing),
        ("Reassuring examination", reassuring_exam),
        ("WBC < 15,000/mm3", wbc_reassuring),
        ("Band:Neutrophil ratio < 0.2", band_ratio_reassuring),
        ("Urinalysis < 10 WBC/hpf & Gram stain negative", urinalysis_reassuring),
        ("CSF < 8 WBC/mm3 & Gram stain negative", csf_reassuring),
        ("Chest X-ray no infiltrate", cxr_reassuring),
        ("Stool no blood / few leukocytes", stool_reassuring),
    ]

    all_met = all(c[1] is True for c in required_criteria)
    risk_category = "Low Risk for SBI" if all_met else "Higher Risk for SBI"

    criteria["required_criteria"] = required_criteria
    criteria["all_criteria_met"] = all_met
    criteria["risk_category"] = risk_category

    return criteria


def format_output(criteria: dict) -> str:
    """Format the Philadelphia Criteria results for display."""
    lines = []
    lines.append("=" * 60)
    lines.append("Philadelphia Criteria in Febrile Infants")
    lines.append("=" * 60)
    lines.append("")

    lines.append("--- Clinical Assessment ---")
    lines.append(f"  Age: {criteria['age_days']} days -> {'PASS' if criteria['age_criteria'] else 'FAIL'}")
    lines.append(f"  Temperature: {criteria['temperature_c']} C -> {'PASS' if criteria['fever_criteria'] else 'FAIL'}")
    lines.append(f"  Well appearing: {'Yes' if criteria['well_appearing'] else 'No'} -> {'PASS' if criteria['well_appearing'] else 'FAIL'}")
    lines.append(f"  Reassuring examination: {'Yes' if criteria['reassuring_exam'] else 'No'} -> {'PASS' if criteria['reassuring_exam'] else 'FAIL'}")
    lines.append("")

    lines.append("--- Laboratory Parameters ---")
    wbc_str = f"{criteria['wbc']} x10^3/uL" if criteria['wbc'] is not None else "Not available"
    lines.append(f"  WBC < 15,000/mm3: {wbc_str} -> {'PASS' if criteria['wbc_reassuring'] else 'FAIL' if criteria['wbc'] is not None else 'FAIL (missing)'}")

    bnr_str = f"{criteria['band_neutrophil_ratio']}" if criteria['band_neutrophil_ratio'] is not None else "Not available"
    lines.append(f"  Band:Neutrophil ratio < 0.2: {bnr_str} -> {'PASS' if criteria['band_ratio_reassuring'] else 'FAIL' if criteria['band_neutrophil_ratio'] is not None else 'FAIL (missing)'}")

    ua_status = 'PASS' if criteria['urinalysis_reassuring'] is True else 'FAIL (missing)' if criteria['urinalysis_reassuring'] is None else 'FAIL'
    lines.append(f"  Urinalysis < 10 WBC/hpf & Gram stain negative: {ua_status}")

    csf_status = 'PASS' if criteria['csf_reassuring'] is True else 'FAIL (missing)' if criteria['csf_reassuring'] is None else 'FAIL'
    lines.append(f"  CSF < 8 WBC/mm3 & Gram stain negative: {csf_status}")

    cxr_status = 'PASS' if criteria['cxr_reassuring'] is True else 'FAIL (missing)' if criteria['cxr_reassuring'] is None else 'FAIL'
    lines.append(f"  Chest X-ray no infiltrate: {cxr_status}")

    stool_status = 'PASS' if criteria['stool_reassuring'] is True else 'FAIL (missing)' if criteria['stool_reassuring'] is None else 'FAIL'
    lines.append(f"  Stool no blood / few leukocytes: {stool_status}")
    lines.append("")

    lines.append("=" * 60)
    lines.append(f"All Philadelphia Criteria met: {'Yes' if criteria['all_criteria_met'] else 'No'}")
    lines.append(f"Risk Category: {criteria['risk_category']}")
    lines.append("=" * 60)
    lines.append("")

    if not criteria['all_criteria_met']:
        lines.append("INTERPRETATION:")
        lines.append("  One or more Philadelphia Criteria are NOT met.")
        lines.append("  The infant is classified as HIGHER RISK for SBI.")
        lines.append("  Recommendation: Admit with empiric antibiotics pending culture results.")
        lines.append("  Note: Missing laboratory results (UA, CSF, CXR) should be obtained")
        lines.append("  before the infant can be classified as low risk.")
    else:
        lines.append("INTERPRETATION:")
        lines.append("  All Philadelphia Criteria are met.")
        lines.append("  The infant is classified as LOW RISK for SBI.")
        lines.append("  Recommendation: May be discharged without antibiotics with close")
        lines.append("  follow-up at 24 and 48 hours (sensitivity 98%, specificity 42%).")

    return "\n".join(lines)


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_patient_data(manager, patient_id)
        criteria = compute_philadelphia_criteria(data)
        output = format_output(criteria)
        print(output)
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Philadelphia Criteria in Febrile Infants Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
