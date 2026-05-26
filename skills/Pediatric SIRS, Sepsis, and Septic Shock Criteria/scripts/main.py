#!/usr/bin/env python3
"""
Pediatric SIRS, Sepsis, and Septic Shock Criteria Calculator

Based on the 2005 International Pediatric Sepsis Consensus Conference
(Goldstein et al., Pediatr Crit Care Med 2005)

Classifies pediatric patients into SIRS, Sepsis, Severe Sepsis, or Septic Shock.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


# Age-specific thresholds based on Goldstein 2005 consensus
SIRS_THRESHOLDS = {
    "neonate_0_7days": {
        "hr_tachy": 180,
        "hr_brady": 100,
        "rr_tachy": 60,
        "wbc_low": 9.0,
        "wbc_high": 30.0,
        "temp_high": 38.5,
        "temp_low": 36.0,
        "map_low": 45,
    },
    "neonate_7_30days": {
        "hr_tachy": 180,
        "hr_brady": 100,
        "rr_tachy": 60,
        "wbc_low": 5.0,
        "wbc_high": 21.0,
        "temp_high": 38.5,
        "temp_low": 36.0,
        "map_low": 45,
    },
    "infant_1_12months": {
        "hr_tachy": 180,
        "hr_brady": 90,
        "rr_tachy": 50,
        "wbc_low": 5.0,
        "wbc_high": 15.0,
        "temp_high": 38.5,
        "temp_low": 36.0,
        "map_low": 50,
    },
    "child_1_2years": {
        "hr_tachy": 160,
        "hr_brady": None,
        "rr_tachy": 40,
        "wbc_low": 6.0,
        "wbc_high": 14.5,
        "temp_high": 38.5,
        "temp_low": 36.0,
        "map_low": 52,
    },
    "child_2_5years": {
        "hr_tachy": 140,
        "hr_brady": None,
        "rr_tachy": 35,
        "wbc_low": 6.0,
        "wbc_high": 14.5,
        "temp_high": 38.5,
        "temp_low": 36.0,
        "map_low": 55,
    },
    "child_5_12years": {
        "hr_tachy": 130,
        "hr_brady": None,
        "rr_tachy": 30,
        "wbc_low": 4.5,
        "wbc_high": 13.0,
        "temp_high": 38.5,
        "temp_low": 36.0,
        "map_low": 60,
    },
    "child_12_18years": {
        "hr_tachy": 110,
        "hr_brady": None,
        "rr_tachy": 20,
        "wbc_low": 4.5,
        "wbc_high": 13.0,
        "temp_high": 38.5,
        "temp_low": 36.0,
        "map_low": 65,
    },
}


def get_age_category(age_days):
    """Determine age category based on age in days."""
    if age_days <= 7:
        return "neonate_0_7days"
    elif age_days <= 30:
        return "neonate_7_30days"
    elif age_days <= 365:
        return "infant_1_12months"
    elif age_days <= 730:
        return "child_1_2years"
    elif age_days <= 1825:
        return "child_2_5years"
    elif age_days <= 4380:
        return "child_5_12years"
    else:
        return "child_12_18years"


def safe_float(value, default=None):
    """Safely convert a value to float."""
    if value is None:
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def safe_int(value, default=None):
    """Safely convert a value to int."""
    if value is None:
        return default
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return default


def parse_mcp_response(response):
    """Parse MCP tool response into a list of row dicts.
    
    Handles various response formats including:
    - Direct list of row dicts
    - {'result': [<list of row dicts>]}
    - {'sql_id': N, 'result': [<list of row dicts>]}
    - String-encoded JSON of any of the above
    - Nested combinations
    """
    # If it's a string, try to parse as JSON first
    if isinstance(response, str):
        try:
            parsed = json.loads(response)
            return parse_mcp_response(parsed)  # recurse with parsed object
        except (json.JSONDecodeError, TypeError):
            return []
    
    # If it's a list, check if items need further unwrapping
    if isinstance(response, list):
        # If the list has one item that looks like an MCP wrapper, unwrap it
        if len(response) == 1 and isinstance(response[0], dict) and "result" in response[0]:
            return parse_mcp_response(response[0])
        return response
    
    # If it's a dict, try to unwrap MCP response format
    if isinstance(response, dict):
        # Handle format: {'sql_id': N, 'result': [...]}
        # or format: {'result': [...]}
        if "result" in response:
            inner = response["result"]
            # Recursively parse the inner content
            return parse_mcp_response(inner)
        # Otherwise it's a data row itself
        return [response]
    
    return []


async def query_patient_data(manager, patient_id):
    """Query all relevant patient data from EHR database."""

    # Get patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, patient_name, gender, birth_date
                    FROM patient_information
                    WHERE patient_id = '{patient_id}'"""
        },
    )
    demo_rows = parse_mcp_response(demo_result)
    demographics = demo_rows[0] if demo_rows else {}

    # Get vital signs - prioritize records with actual values, most recent first
    # Use COALESCE ordering to prefer records with non-null temperature and heart_rate
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT temperature, heart_rate, pulse, breathe,
                    systolic_pressure, diastolic_pressure
                    FROM vital_signs
                    WHERE patient_id = '{patient_id}'
                      AND (temperature IS NOT NULL OR heart_rate IS NOT NULL)
                    ORDER BY 
                        COALESCE(measure_time, '1970-01-01'::timestamp) DESC,
                        after_delivery_days ASC
                    LIMIT 1"""
        },
    )
    vs_rows = parse_mcp_response(vs_result)
    vital_signs = vs_rows[0] if vs_rows else {}

    # Get laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
                    FROM laboratory_result
                    WHERE patient_id = '{patient_id}'
                    ORDER BY report_time DESC"""
        },
    )
    lab_rows = parse_mcp_response(lab_result)

    # Parse lab results into a dictionary keyed by lowercase test_item_name
    # Also create aliases for common test name variations
    LAB_ALIASES = {
        "white blood cell count": ["wbc", "white blood cell", "wbc count"],
        "absolute neutrophil count": ["anc", "neutrophil count"],
        "absolute lymphocyte count": ["alc", "lymphocyte count"],
        "bands": ["band neutrophils %", "band", "bands %", "immature granulocytes", "band forms"],
        "platelet count": ["platelets", "plt", "platelet"],
        "c-reactive protein": ["crp", "c reactive protein"],
        "procalcitonin": ["pct"],
        "lactate": ["lactic acid", "serum lactate"],
        "creatinine": ["cr", "serum creatinine"],
        "blood urea nitrogen": ["bun"],
        "alanine aminotransferase": ["alt", "sgpt"],
        "aspartate aminotransferase": ["ast", "sgot"],
        "total bilirubin": ["bili", "bilirubin", "t bili"],
        "inr": ["international normalized ratio"],
        "fibrinogen": ["fibrinogen level"],
        "d-dimer": ["d dimer", "ddimer"],
        "spo2": ["oxygen saturation", "o2 saturation", "pulse oximetry"],
        "hemoglobin": ["hb", "hgb"],
        "hematocrit": ["hct"],
    }

    labs = {}
    for item in lab_rows:
        test_name = item.get("test_item_name", "").lower().strip()
        result_val = item.get("test_result")
        lab_entry = {
            "value": result_val,
            "unit": item.get("unit"),
            "normal_low": item.get("normal_low"),
            "normal_high": item.get("normal_high"),
            "abnormal_flag": item.get("abnormal_flag"),
        }
        labs[test_name] = lab_entry
        # Add aliases
        if test_name in LAB_ALIASES:
            for alias in LAB_ALIASES[test_name]:
                labs[alias] = lab_entry

    # Get admission record for clinical context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT chief_complaints, present_illness, physical_examination,
                    admission_diagnosis
                    FROM admission_record
                    WHERE patient_id = '{patient_id}'
                    LIMIT 1"""
        },
    )
    admit_rows = parse_mcp_response(admit_result)
    admission = admit_rows[0] if admit_rows else {}

    return demographics, vital_signs, labs, admission


def assess_sirs(vital_signs, labs, thresholds):
    """Assess SIRS criteria based on vital signs and lab results."""
    sirs_criteria = {}

    # 1. Temperature
    temp = safe_float(vital_signs.get("temperature"))
    if temp is not None:
        temp_abnormal = temp > thresholds["temp_high"] or temp < thresholds["temp_low"]
    else:
        temp_abnormal = False
    sirs_criteria["temperature"] = {
        "met": temp_abnormal,
        "value": temp,
        "threshold_high": thresholds["temp_high"],
        "threshold_low": thresholds["temp_low"],
    }

    # 2. Heart Rate
    hr = safe_float(vital_signs.get("heart_rate") or vital_signs.get("pulse"))
    if hr is not None:
        hr_abnormal = hr > thresholds["hr_tachy"]
        if thresholds.get("hr_brady") is not None:
            hr_abnormal = hr_abnormal or hr < thresholds["hr_brady"]
    else:
        hr_abnormal = False
    sirs_criteria["heart_rate"] = {
        "met": hr_abnormal,
        "value": hr,
        "threshold_tachy": thresholds["hr_tachy"],
        "threshold_brady": thresholds.get("hr_brady"),
    }

    # 3. Respiratory Rate
    rr = safe_float(vital_signs.get("breathe"))
    if rr is not None:
        rr_abnormal = rr > thresholds["rr_tachy"]
    else:
        rr_abnormal = False
    sirs_criteria["respiratory_rate"] = {
        "met": rr_abnormal,
        "value": rr,
        "threshold_tachy": thresholds["rr_tachy"],
    }

    # 4. Leukocyte count or band forms
    # WBC - try direct WBC first, then derive from ANC + ALC if not available
    wbc_data = labs.get("white blood cell count", labs.get("wbc", {}))
    wbc_value = safe_float(wbc_data.get("value"))
    wbc_derived = False

    if wbc_value is None:
        # Try to derive WBC from ANC + ALC
        anc_data = labs.get("absolute neutrophil count", labs.get("anc", {}))
        alc_data = labs.get("absolute lymphocyte count", labs.get("alc", {}))
        anc_value = safe_float(anc_data.get("value"))
        alc_value = safe_float(alc_data.get("value"))
        if anc_value is not None and alc_value is not None:
            # ANC and ALC may be in cells/uL (e.g., 12400) or in x10^3/uL (e.g., 12.4)
            # Normalize to x10^3/uL to match WBC threshold units
            # If values > 1000, assume cells/uL and convert
            anc_normalized = anc_value / 1000.0 if anc_value > 1000 else anc_value
            alc_normalized = alc_value / 1000.0 if alc_value > 1000 else alc_value
            # Other cells (monocytes, eosinophils, basophils) typically ~5-10% of WBC
            # So WBC ≈ (ANC + ALC) / 0.90 as approximation
            wbc_value = (anc_normalized + alc_normalized) / 0.90  # approximate total WBC in x10^3/uL
            wbc_derived = True

    wbc_normal_low = safe_float(wbc_data.get("normal_low"), thresholds["wbc_low"])
    wbc_normal_high = safe_float(wbc_data.get("normal_high"), thresholds["wbc_high"])

    wbc_abnormal = False
    if wbc_value is not None:
        wbc_abnormal = wbc_value < wbc_normal_low or wbc_value > wbc_normal_high

    # Bands
    bands_data = labs.get("bands", labs.get("band neutrophils %", {}))
    bands_value = safe_float(bands_data.get("value"))
    bands_abnormal = False
    if bands_value is not None:
        bands_abnormal = bands_value > 10

    leukocyte_abnormal = wbc_abnormal or bands_abnormal
    sirs_criteria["leukocyte_bands"] = {
        "met": leukocyte_abnormal,
        "wbc_value": wbc_value,
        "wbc_derived": wbc_derived,
        "wbc_abnormal": wbc_abnormal,
        "bands_value": bands_value,
        "bands_abnormal": bands_abnormal,
    }

    # SIRS determination
    criteria_met_count = sum(1 for c in sirs_criteria.values() if c["met"])
    has_temp_or_wbc = sirs_criteria["temperature"]["met"] or sirs_criteria["leukocyte_bands"]["met"]
    sirs_present = criteria_met_count >= 2 and has_temp_or_wbc

    return sirs_present, sirs_criteria, criteria_met_count


def assess_organ_dysfunction(vital_signs, labs, admission, thresholds):
    """Assess organ dysfunction for severe sepsis/septic shock determination."""
    organ_dysfunction = {}

    # Cardiovascular dysfunction
    cv_dysfunction = False
    cv_details = []

    # Combine clinical text for parsing
    physical_exam = admission.get("physical_examination", "") or ""
    present_illness = admission.get("present_illness", "") or ""
    clinical_text = (physical_exam + " " + present_illness).lower()

    # Check MAP if available from structured data
    sys_bp = safe_float(vital_signs.get("systolic_pressure"))
    dia_bp = safe_float(vital_signs.get("diastolic_pressure"))
    if sys_bp is not None and dia_bp is not None:
        map_val = (sys_bp + 2 * dia_bp) / 3
        if map_val < thresholds["map_low"]:
            cv_dysfunction = True
            cv_details.append(f"Hypotension: MAP {map_val:.0f} < {thresholds['map_low']} mmHg")

    # Try to parse MAP from clinical text if not in structured data
    if sys_bp is None or dia_bp is None:
        map_match = re.search(r'map\s*(\d+)', clinical_text)
        if map_match:
            map_val = float(map_match.group(1))
            if map_val < thresholds["map_low"]:
                cv_dysfunction = True
                cv_details.append(f"Hypotension: MAP {map_val:.0f} < {thresholds['map_low']} mmHg")

    # Check lactate
    lactate_data = labs.get("lactate", {})
    lactate_value = safe_float(lactate_data.get("value"))
    if lactate_value is not None and lactate_value > 4:
        cv_dysfunction = True
        cv_details.append(f"Elevated lactate: {lactate_value} > 4 mmol/L")

    # Check for vasopressor use in clinical notes
    if "vasopressor" in clinical_text or "dopamine" in clinical_text or "epinephrine" in clinical_text or "norepinephrine" in clinical_text:
        cv_dysfunction = True
        cv_details.append("Vasopressor requirement noted")

    organ_dysfunction["cardiovascular"] = {"present": cv_dysfunction, "details": cv_details}

    # Respiratory dysfunction
    resp_dysfunction = False
    resp_details = []

    spo2_data = labs.get("spo2", labs.get("oxygen saturation", {}))
    spo2_value = safe_float(spo2_data.get("value"))
    if spo2_value is not None and spo2_value < 90:
        resp_dysfunction = True
        resp_details.append(f"Hypoxemia: SpO2 {spo2_value}%")

    if "ventilat" in clinical_text or "intubat" in clinical_text or "ards" in clinical_text:
        resp_dysfunction = True
        resp_details.append("Mechanical ventilation or ARDS noted")

    organ_dysfunction["respiratory"] = {"present": resp_dysfunction, "details": resp_details}

    # Hematologic dysfunction
    heme_dysfunction = False
    heme_details = []

    plt_data = labs.get("platelet count", {})
    plt_value = safe_float(plt_data.get("value"))
    if plt_value is not None and plt_value < 80:
        heme_dysfunction = True
        heme_details.append(f"Thrombocytopenia: Platelets {plt_value} < 80 x10^3/uL")

    inr_data = labs.get("inr", {})
    inr_value = safe_float(inr_data.get("value"))
    if inr_value is not None and inr_value > 1.5:
        heme_dysfunction = True
        heme_details.append(f"Coagulopathy: INR {inr_value} > 1.5")

    fib_data = labs.get("fibrinogen", {})
    fib_value = safe_float(fib_data.get("value"))
    if fib_value is not None and fib_value < 100:
        heme_dysfunction = True
        heme_details.append(f"Low fibrinogen: {fib_value} < 100 mg/dL")

    d_dimer_data = labs.get("d-dimer", {})
    # D-dimer elevation alone is not sufficient for DIC/hematologic dysfunction

    organ_dysfunction["hematologic"] = {"present": heme_dysfunction, "details": heme_details}

    # Neurological dysfunction
    neuro_dysfunction = False
    neuro_details = []

    if "gcs" in clinical_text:
        # Try to parse GCS
        gcs_match = re.search(r"gcs\s*(\d+)", clinical_text)
        if gcs_match:
            gcs_value = int(gcs_match.group(1))
            if gcs_value <= 11:
                neuro_dysfunction = True
                neuro_details.append(f"Depressed GCS: {gcs_value} ≤ 11")

    # Check for acute mental status change
    if "lethargic" in clinical_text or "obtunded" in clinical_text or "comatose" in clinical_text:
        neuro_dysfunction = True
        neuro_details.append("Acute change in mental status noted")

    organ_dysfunction["neurological"] = {"present": neuro_dysfunction, "details": neuro_details}

    # Renal dysfunction
    renal_dysfunction = False
    renal_details = []

    cr_data = labs.get("creatinine", {})
    cr_value = safe_float(cr_data.get("value"))
    if cr_value is not None:
        # Age-specific creatinine thresholds for renal dysfunction
        # For neonates: >1.0 mg/dL is concerning
        if cr_value > 1.0:
            renal_dysfunction = True
            renal_details.append(f"Elevated creatinine: {cr_value} mg/dL")

    bun_data = labs.get("bun", labs.get("blood urea nitrogen", {}))
    bun_value = safe_float(bun_data.get("value"))

    organ_dysfunction["renal"] = {"present": renal_dysfunction, "details": renal_details}

    # Hepatic dysfunction
    hepatic_dysfunction = False
    hepatic_details = []

    alt_data = labs.get("alt", labs.get("alanine aminotransferase", {}))
    alt_value = safe_float(alt_data.get("value"))
    if alt_value is not None and alt_value > 100:
        hepatic_dysfunction = True
        hepatic_details.append(f"Elevated ALT: {alt_value} U/L")

    ast_data = labs.get("ast", labs.get("aspartate aminotransferase", {}))
    ast_value = safe_float(ast_data.get("value"))

    bili_data = labs.get("total bilirubin", {})
    bili_value = safe_float(bili_data.get("value"))

    organ_dysfunction["hepatic"] = {"present": hepatic_dysfunction, "details": hepatic_details}

    return organ_dysfunction


def assess_suspected_infection(labs, admission):
    """Assess whether there is suspected or proven infection."""
    suspected = False
    evidence = []

    present_illness = (admission.get("present_illness", "") or "").lower()
    admission_diagnosis = (admission.get("admission_diagnosis", "") or "").lower()
    chief_complaints = (admission.get("chief_complaints", "") or "").lower()
    combined_text = f"{present_illness} {admission_diagnosis} {chief_complaints}"

    # Check for sepsis-related diagnoses
    if "sepsis" in admission_diagnosis or "infection" in admission_diagnosis:
        suspected = True
        evidence.append("Sepsis/infection noted in admission diagnosis")

    # Check for maternal risk factors (neonatal context)
    maternal_risk_keywords = ["intrapartum fever", "maternal fever", "prolonged rupture",
                              "prolonged rom", "rupture of membranes",
                              "chorioamnionitis", "gbs",
                              "group b strep", "membrane rupture",
                              "no intrapartum antibiotics",
                              "less than 2 hours prior to delivery"]
    for keyword in maternal_risk_keywords:
        if keyword in combined_text:
            suspected = True
            evidence.append(f"Maternal risk factor: {keyword}")
            break

    # Check for fever as chief complaint
    if "fever" in chief_complaints:
        if not suspected:
            suspected = True
        evidence.append("Fever as chief complaint")

    # Check for elevated inflammatory markers
    crp_data = labs.get("c-reactive protein", labs.get("crp", {}))
    crp_value = safe_float(crp_data.get("value"))
    if crp_value is not None and crp_value > 10:
        evidence.append(f"Elevated CRP: {crp_value}")

    procalc_data = labs.get("procalcitonin", {})
    procalc_value = safe_float(procalc_data.get("value"))
    if procalc_value is not None and procalc_value > 2:
        evidence.append(f"Elevated procalcitonin: {procalc_value}")

    return suspected, evidence


async def main(patient_id):
    """Main calculation function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 0: Query patient data
        demographics, vital_signs, labs, admission = await query_patient_data(manager, patient_id)

        # Determine age category
        birth_date = demographics.get("birth_date")
        if birth_date:
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
            age_days = (date.today() - birth_date).days
        else:
            # Try to infer from admission context or default to neonate
            present_illness = (admission.get("present_illness", "") or "").lower()
            if "neonate" in present_illness or "hours old" in present_illness or "day old" in present_illness:
                age_days = 1  # Approximate as 1 day for neonate
            else:
                age_days = 1  # Default

        age_category = get_age_category(age_days)
        thresholds = SIRS_THRESHOLDS[age_category]

        # Step 1: SIRS Assessment
        sirs_present, sirs_criteria, criteria_met_count = assess_sirs(vital_signs, labs, thresholds)

        # Step 2: Sepsis Assessment
        suspected_infection, infection_evidence = assess_suspected_infection(labs, admission)
        sepsis_present = sirs_present and suspected_infection

        # Step 3: Organ Dysfunction Assessment
        organ_dysfunction = assess_organ_dysfunction(vital_signs, labs, admission, thresholds)

        # Step 4: Severe Sepsis Assessment
        organ_dysfunction_count = sum(1 for od in organ_dysfunction.values() if od["present"])
        cv_dysfunction = organ_dysfunction["cardiovascular"]["present"]
        severe_sepsis = sepsis_present and (cv_dysfunction or organ_dysfunction_count >= 2)

        # Step 5: Septic Shock Assessment
        septic_shock = sepsis_present and cv_dysfunction

        # Build results
        print("=" * 70)
        print("PEDIATRIC SIRS, SEPSIS, AND SEPTIC SHOCK ASSESSMENT")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        print(f"Age Category: {age_category} (~{age_days} days)")
        print(f"Age-Specific Thresholds Used: {thresholds}")

        print("\n" + "=" * 70)
        print("STEP 1: SIRS CRITERIA")
        print("=" * 70)
        print(f"Requirement: ≥2 of 4 criteria (one must be temperature or WBC)")
        for criterion, details in sirs_criteria.items():
            status = "✓ MET" if details["met"] else "✗ Not Met"
            print(f"  {criterion}: {status}")
            for k, v in details.items():
                if k != "met":
                    print(f"    {k}: {v}")
        print(f"\n  Criteria met: {criteria_met_count}/4")
        print(f"  *** SIRS: {'PRESENT' if sirs_present else 'NOT PRESENT'} ***")

        print("\n" + "=" * 70)
        print("STEP 2: SEPSIS")
        print("=" * 70)
        print(f"  SIRS present: {'Yes' if sirs_present else 'No'}")
        print(f"  Suspected/proven infection: {'Yes' if suspected_infection else 'No'}")
        if infection_evidence:
            print("  Infection evidence:")
            for e in infection_evidence:
                print(f"    - {e}")
        print(f"  *** SEPSIS: {'PRESENT' if sepsis_present else 'NOT PRESENT'} ***")

        print("\n" + "=" * 70)
        print("STEP 3: ORGAN DYSFUNCTION")
        print("=" * 70)
        for organ, details in organ_dysfunction.items():
            status = "DYSFUNCTION" if details["present"] else "Normal"
            print(f"  {organ}: {status}")
            if details["details"]:
                for d in details["details"]:
                    print(f"    - {d}")
        print(f"\n  Total organ dysfunctions: {organ_dysfunction_count}")

        print("\n" + "=" * 70)
        print("STEP 4: SEVERE SEPSIS")
        print("=" * 70)
        print(f"  Sepsis present: {'Yes' if sepsis_present else 'No'}")
        print(f"  CV dysfunction: {'Yes' if cv_dysfunction else 'No'}")
        print(f"  ≥2 organ dysfunctions: {'Yes' if organ_dysfunction_count >= 2 else 'No'}")
        print(f"  *** SEVERE SEPSIS: {'YES' if severe_sepsis else 'NO'} ***")

        print("\n" + "=" * 70)
        print("STEP 5: SEPTIC SHOCK")
        print("=" * 70)
        print(f"  Sepsis present: {'Yes' if sepsis_present else 'No'}")
        print(f"  CV dysfunction: {'Yes' if cv_dysfunction else 'No'}")
        print(f"  *** SEPTIC SHOCK: {'YES' if septic_shock else 'NO'} ***")

        print("\n" + "=" * 70)
        print("FINAL CLASSIFICATION")
        print("=" * 70)
        if septic_shock:
            classification = "SEPTIC SHOCK"
        elif severe_sepsis:
            classification = "SEVERE SEPSIS"
        elif sepsis_present:
            classification = "SEPSIS"
        elif sirs_present:
            classification = "SIRS (without proven/suspected infection)"
        else:
            classification = "No SIRS/Sepsis criteria met"

        print(f"\n  Classification: {classification}")

        # Output JSON result
        result = {
            "patient_id": patient_id,
            "age_category": age_category,
            "age_days_approx": age_days,
            "sirs_present": sirs_present,
            "sirs_criteria_count": criteria_met_count,
            "sirs_criteria": {k: v["met"] for k, v in sirs_criteria.items()},
            "sepsis_present": sepsis_present,
            "severe_sepsis": severe_sepsis,
            "septic_shock": septic_shock,
            "organ_dysfunction_count": organ_dysfunction_count,
            "organ_dysfunction": {k: v["present"] for k, v in organ_dysfunction.items()},
            "classification": classification,
        }
        print(f"\n--- JSON RESULT ---")
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pediatric SIRS, Sepsis, and Septic Shock Criteria Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
