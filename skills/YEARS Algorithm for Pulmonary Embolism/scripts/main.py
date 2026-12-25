#!/usr/bin/env python3
"""
YEARS Algorithm for Pulmonary Embolism (PE)

The YEARS algorithm uses 3 clinical criteria combined with D-dimer
to safely rule out pulmonary embolism and reduce unnecessary CTPA imaging.

Criteria (each worth 1 point):
1. Clinical signs of DVT
2. Hemoptysis
3. PE is most likely diagnosis

D-dimer thresholds:
- YEARS score = 0: D-dimer < 1000 ng/mL FEU -> PE excluded
- YEARS score >= 1: D-dimer < 500 ng/mL FEU -> PE excluded
- YEARS score = 3: CTPA indicated regardless of D-dimer
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_query_result(raw_result) -> list:
    """Parse the raw query result into a list of row dicts."""
    parsed = None
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_result, list):
        parsed = raw_result
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        return []

    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and "result" in first_item:
            result_val = first_item["result"]
            if isinstance(result_val, list):
                return result_val
            return []
        return parsed

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient data relevant to YEARS algorithm."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT ar.visit_id, ar.admission_time, ar.chief_complaints, ar.present_illness, ar.physical_examination,
                   ar.admission_diagnosis, ar.initial_diagnosis
            FROM admission_record ar
            WHERE ar.patient_id = '{patient_id}' AND ar.is_valid = true
            ORDER BY ar.create_time DESC
            LIMIT 3;
            """
        }
    )
    admission = parse_query_result(admit_result)

    # Get visit_id from the most recent admission
    visit_id = admission[0].get("visit_id", "") if admission else ""
    admission_time = admission[0].get("admission_time", None) if admission else None

    # Query D-dimer from laboratory results - match by visit_id and pick closest to admission time
    d_dimer_query = f"""
        SELECT lr.test_result, lr.unit, lr.normal_high, lr.reference_range, lr.report_time
        FROM laboratory_result lr
        WHERE lr.patient_id = '{patient_id}' AND lr.is_valid = true
          AND (lr.test_item_name ILIKE '%d-dimer%' OR lr.test_item_name ILIKE '%D-dimer%')
        """
    if visit_id:
        d_dimer_query += f" AND lr.visit_id = '{visit_id}'"
    if admission_time:
        d_dimer_query += f" ORDER BY ABS(EXTRACT(EPOCH FROM (lr.report_time - TIMESTAMP '{admission_time}'))) ASC LIMIT 1;"
    else:
        d_dimer_query += " ORDER BY lr.report_time DESC LIMIT 1;"

    d_dimer_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": d_dimer_query}
    )
    d_dimer = parse_query_result(d_dimer_result)

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT dr.diagnosis_name, dr.diagnosis_class_name, dr.main_flag
            FROM diagnostic_record dr
            WHERE dr.patient_id = '{patient_id}' AND dr.is_valid = true
            ORDER BY dr.diagnosis_time DESC
            LIMIT 20;
            """
        }
    )
    diagnostics = parse_query_result(diag_result)

    await manager.cleanup()

    return {
        "admission": admission,
        "d_dimer": d_dimer,
        "diagnostics": diagnostics
    }


def evaluate_years_criteria(data: dict) -> dict:
    """
    Evaluate each YEARS criterion based on the patient data.

    Returns a dictionary with each criterion, whether it's met,
    and the overall result with D-dimer interpretation.
    """
    criteria = {}

    # ---- Parse admission record ----
    admit_rows = data.get("admission", [])
    present_illness = ""
    physical_examination = ""
    chief_complaints = ""
    admission_diagnosis = ""
    initial_diagnosis = ""
    if admit_rows and len(admit_rows) > 0:
        present_illness = admit_rows[0].get("present_illness", "") or ""
        physical_examination = admit_rows[0].get("physical_examination", "") or ""
        chief_complaints = admit_rows[0].get("chief_complaints", "") or ""
        admission_diagnosis = admit_rows[0].get("admission_diagnosis", "") or ""
        initial_diagnosis = admit_rows[0].get("initial_diagnosis", "") or ""

    # Combine all text fields for keyword searching
    all_text = f"{chief_complaints} {present_illness} {physical_examination}".lower()
    diagnosis_text = f"{admission_diagnosis} {initial_diagnosis}".lower()

    # ---- Parse diagnostic records ----
    diag_rows = data.get("diagnostics", [])
    diag_names = [d.get("diagnosis_name", "").lower() for d in diag_rows if d.get("diagnosis_name")]

    # ---- Parse D-dimer ----
    d_dimer_rows = data.get("d_dimer", [])
    d_dimer_value = None
    d_dimer_unit = ""
    if d_dimer_rows and len(d_dimer_rows) > 0:
        try:
            d_dimer_value = float(d_dimer_rows[0].get("test_result", ""))
            d_dimer_unit = d_dimer_rows[0].get("unit", "") or ""
        except (ValueError, TypeError):
            d_dimer_value = None

    # ===== YEARS CRITERIA EVALUATION =====

    # ---- Criterion 1: Clinical signs of DVT (1 point) ----
    dvt_signs = False
    if re.search(r'unilateral.*?(leg|calf|lower\s+extremit|limb)', all_text):
        dvt_signs = True
    elif re.search(r'(left|right)\s*(calf|leg|lower\s+extremit|limb).{0,30}(swell|edema|pain|tenderness)', all_text):
        dvt_signs = True
    elif re.search(r'(calf|leg|lower\s+extremit).{0,30}(swell|edema|pain|tenderness)', all_text):
        dvt_signs = True
    elif re.search(r'(swell|edema).{0,30}(calf|leg|lower\s+extremit|limb)', all_text):
        dvt_signs = True
    elif re.search(r'pitting\s+edema', all_text):
        dvt_signs = True
    elif re.search(r'calf\s+(pain|tenderness|swelling)', all_text):
        dvt_signs = True
    elif re.search(r'positive\s+homans', all_text):
        dvt_signs = True
    # Check for denial
    if re.search(r'(no|denies|deny|without)\s+.{0,50}(leg|calf|lower\s+extremit).{0,30}(swell|edema|pain|tenderness)', all_text):
        dvt_signs = False
    if re.search(r'(no|denies|deny|without)\s+.{0,30}(swell|edema|pain|tenderness).{0,50}(leg|calf|lower\s+extremit)', all_text):
        dvt_signs = False

    criteria["clinical_signs_dvt"] = {
        "description": "Clinical signs of DVT (leg swelling, pain on palpation)",
        "points": 1,
        "met": dvt_signs,
        "evidence": "Clinical DVT signs present" if dvt_signs else "No clinical DVT signs"
    }

    # ---- Criterion 2: Hemoptysis (1 point) ----
    hemoptysis_present = False
    if re.search(r'hemoptysis|coughing\s+up\s+blood|blood\s+in\s+sputum|bloody\s+sputum', all_text):
        hemoptysis_present = True
    # Check for denial
    if re.search(r'(denies|deny|no|without)\s+([\w,;]+\s+){0,5}hemoptysis', all_text):
        hemoptysis_present = False
    if re.search(r'(denies|deny|no|without)\s+([\w,;]+\s+){0,5}(coughing\s+up\s+blood|blood\s+in\s+sputum|bloody\s+sputum)', all_text):
        hemoptysis_present = False

    criteria["hemoptysis"] = {
        "description": "Hemoptysis",
        "points": 1,
        "met": hemoptysis_present,
        "evidence": "Hemoptysis present" if hemoptysis_present else "No hemoptysis"
    }

    # ---- Criterion 3: PE is most likely diagnosis (1 point) ----
    pe_most_likely = False
    # Check if admission/initial diagnosis specifically identifies PE
    if re.search(r'(pulmonary\s+embol|pe\\b|embol)', diagnosis_text):
        pe_most_likely = True
    # Also check the combined text for explicit statements about PE being most likely
    if re.search(r'(pe|pulmonary\s+embol).{0,30}(most\s+likely|likely\s+diagnosis|primary\s+diagnosis|working\s+diagnosis)', all_text):
        pe_most_likely = True
    if re.search(r'(most\s+likely|likely\s+diagnosis).{0,30}(pe|pulmonary\s+embol)', all_text):
        pe_most_likely = True
    # Check diagnostic records for PE
    for dn in diag_names:
        if re.search(r'pulmonary\s+embol', dn):
            pe_most_likely = True
    # Check if PE is explicitly denied as most likely
    if re.search(r'(pe|pulmonary\s+embol).{0,30}(unlikely|less\s+likely|not\s+likely|ruled\s+out|excluded)', all_text):
        pe_most_likely = False

    criteria["pe_most_likely_diagnosis"] = {
        "description": "PE is most likely diagnosis",
        "points": 1,
        "met": pe_most_likely,
        "evidence": "PE identified as most likely diagnosis" if pe_most_likely else "PE not identified as most likely diagnosis"
    }

    # ===== CALCULATE YEARS SCORE =====
    years_score = sum(c["points"] for c in criteria.values() if c["met"])

    # ===== D-DIMER THRESHOLD AND RECOMMENDATION =====
    if years_score == 0:
        d_dimer_threshold = 1000
    else:
        d_dimer_threshold = 500

    if years_score == 3:
        pe_excluded = False
        recommendation = "CTPA indicated (YEARS score = 3, regardless of D-dimer result)"
    elif d_dimer_value is not None and d_dimer_value < d_dimer_threshold:
        pe_excluded = True
        recommendation = (
            f"PE excluded (YEARS score = {years_score}, "
            f"D-dimer {d_dimer_value:.0f} < {d_dimer_threshold} ng/mL FEU)"
        )
    elif d_dimer_value is not None:
        pe_excluded = False
        recommendation = (
            f"CTPA indicated (YEARS score = {years_score}, "
            f"D-dimer {d_dimer_value:.0f} >= {d_dimer_threshold} ng/mL FEU)"
        )
    else:
        pe_excluded = False
        recommendation = f"CTPA indicated (YEARS score = {years_score}, D-dimer not available)"

    return {
        "criteria": criteria,
        "years_score": years_score,
        "d_dimer_value": d_dimer_value,
        "d_dimer_unit": d_dimer_unit,
        "d_dimer_threshold": d_dimer_threshold,
        "pe_excluded": pe_excluded,
        "recommendation": recommendation
    }


async def calculate_years(patient_id: str) -> dict:
    """
    Main function to calculate YEARS algorithm for a given patient.

    Args:
        patient_id: The patient identifier in the EHR system.

    Returns:
        Dictionary with YEARS criteria, score, and recommendation.
    """
    # Get patient data from EHR
    data = await get_patient_data(patient_id)

    # Evaluate YEARS criteria and D-dimer
    result = evaluate_years_criteria(data)

    result["patient_id"] = patient_id
    return result


def main():
    parser = argparse.ArgumentParser(
        description="YEARS Algorithm for Pulmonary Embolism"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_years(args.patient_id))

    print("=" * 60)
    print("YEARS Algorithm for Pulmonary Embolism (PE)")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print()
    print("YEARS Criteria:")
    print("-" * 40)
    for key, c in result["criteria"].items():
        status = "Yes (+1)" if c["met"] else "No (+0)"
        print(f"  {c['description']}: {status} - {c['evidence']}")
    print()
    print(f"YEARS Score: {result['years_score']}")
    print()
    d_dimer_str = f"{result['d_dimer_value']:.0f} {result['d_dimer_unit']}" if result["d_dimer_value"] is not None else "Not available"
    print(f"D-dimer: {d_dimer_str}")
    threshold_rule = "score 0 -> 1000" if result["years_score"] == 0 else "score >= 1 -> 500"
    print(f"D-dimer threshold applied: {result['d_dimer_threshold']} ng/mL FEU ({threshold_rule})")
    print()
    print(f"PE Excluded: {result['pe_excluded']}")
    print(f"Recommendation: {result['recommendation']}")
    print("=" * 60)


if __name__ == "__main__":
    main()