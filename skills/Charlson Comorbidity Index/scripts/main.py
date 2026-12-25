#!/usr/bin/env python3
"""
Charlson Comorbidity Index (CCI) Calculator

Quantifies cumulative comorbidity burden using ICD-10 diagnoses from EHR,
laboratory results (creatinine for renal staging), and patient age.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ICD-10 code patterns mapped to CCI categories
CCI_COMORBIDITY_MAP = {
    "Myocardial Infarction": {
        "points": 1,
        "patterns": ["I21[0-9]", "I25.2"],
    },
    "Congestive Heart Failure": {
        "points": 1,
        "patterns": ["I50[0-9]"],
    },
    "Peripheral Vascular Disease": {
        "points": 1,
        "patterns": ["I73[0-9]", "I74[0-9]", "I75[0-9]"],
    },
    "Cerebrovascular Disease": {
        "points": 2,
        "patterns": [
            "I64", "I65[0-9]", "I66[0-9]", "I67[0-9]",
            "I68[0-9]", "I69[0-9]", "G45[0-9]",
            "Z86.71", "Z86.72", "Z86.73",
        ],
    },
    "Chronic Pulmonary Disease": {
        "points": 1,
        "patterns": ["J40", "J41[0-9]", "J42", "J43[0-9]", "J44[0-9]", "J45[0-9]", "J46", "J47[0-9]", "J48[0-9]"],
    },
    "Rheumatologic Disease": {
        "points": 1,
        "patterns": ["L10[0-9]", "L12[0-9]", "L14[0-9]", "L40[0-9]", "L41[0-9]", "L42[0-9]", "L43[0-9]", "L44[0-9]", "M05[0-9]", "M06[0-9]", "M07[0-9]", "M08[0-9]", "M09[0-9]", "M45[0-9]", "M46[0-9]", "M47[0-9]", "M48[0-9]", "M49[0-9]", "M19[0-9]"],
    },
    "Liver Disease": {
        "points": 1,
        "patterns": [
            "B15[0-9]", "B16[0-9]", "B17[0-9]", "B18[0-9]", "B19[0-9]",
            "B33.0", "B33.1", "B33.2", "B33.8", "B33.9",
            "K70[0-9]", "K71[0-9]", "K72[0-9]", "K73[0-9]",
            "K74[0-9]", "K75[0-9]", "K76[0-9]", "K77[0-9]",
            "Z94.4",
        ],
    },
    "Diabetes without End-Organ Damage": {
        "points": 1,
        "patterns": ["E10.9", "E11.9"],
        "description": "Diabetes without end-organ complications",
    },
    "Diabetes with End-Organ Damage": {
        "points": 2,
        "patterns": [
            "E10.0", "E10.1", "E10.2", "E10.3", "E10.4",
            "E11.0", "E11.1", "E11.2", "E11.3", "E11.4",
        ],
        "description": "Diabetes with end-organ complications",
    },
    "Hemiplegia": {
        "points": 2,
        "patterns": ["G80[0-9]", "G81[0-9]", "G82[0-9]", "G83[0-9]", "G84[0-9]"],
    },
    "Cancer": {
        "points": 1,
        "patterns": ["C00[0-9]", "C01[0-9]", "C02[0-9]", "C03[0-9]", "C04[0-9]",
                     "C05[0-9]", "C06[0-9]", "C07[0-9]", "C08[0-9]", "C09[0-9]",
                     "C10[0-9]", "C11[0-9]", "C12[0-9]", "C13[0-9]", "C14[0-9]",
                     "C15[0-9]", "C16[0-9]", "C17[0-9]", "C18[0-9]", "C19[0-9]",
                     "C20[0-9]", "C21[0-9]", "C22[0-9]", "C23[0-9]", "C24[0-9]",
                     "C25[0-9]", "C26[0-9]", "C27[0-9]", "C28[0-9]", "C29[0-9]",
                     "C30[0-9]", "C31[0-9]", "C32[0-9]", "C33[0-9]", "C34[0-9]",
                     "C35[0-9]", "C36[0-9]", "C37[0-9]", "C38[0-9]", "C39[0-9]",
                     "C40[0-9]", "C41[0-9]", "C43[0-9]", "C44[0-9]", "C45[0-9]",
                     "C46[0-9]", "C47[0-9]", "C48[0-9]", "C49[0-9]", "C50[0-9]",
                     "C51[0-9]", "C52[0-9]", "C53[0-9]", "C54[0-9]", "C55[0-9]",
                     "C56[0-9]", "C57[0-9]", "C58[0-9]", "C59[0-9]", "C60[0-9]",
                     "C61[0-9]", "C62[0-9]", "C63[0-9]", "C64[0-9]", "C65[0-9]",
                     "C66[0-9]", "C67[0-9]", "C68[0-9]", "C69[0-9]", "C70[0-9]",
                     "C71[0-9]", "C72[0-9]", "C73[0-9]", "C74[0-9]", "C75[0-9]",
                     "C76[0-9]", "C77[0-9]", "C78[0-9]", "C79[0-9]", "C80[0-9]"],
    },
    "Leukemia": {
        "points": 2,
        "patterns": ["C91[0-9]", "C92[0-9]", "C93[0-9]", "C94[0-9]", "C95[0-9]"],
    },
    "Lymphoma": {
        "points": 2,
        "patterns": ["C81[0-9]", "C82[0-9]", "C83[0-9]", "C84[0-9]",
                     "C85[0-9]", "C86[0-9]", "C87[0-9]", "C88[0-9]", "C89[0-9]"],
    },
    "AIDS": {
        "points": 6,
        "patterns": ["B20", "B21[0-9]", "B22[0-9]", "B23[0-9]", "B24"],
    },
}

# CKD diagnostic codes
CKD_CODE_PATTERNS = [
    "N18.0", "N18.1", "N18.2", "N18.3", "N18.4",
    "N18.5", "N18.9", "N19",
]


def get_age_points(age):
    """Calculate age points for CCI. Each decade above 50 adds 1 point."""
    if age < 50:
        return 0
    return age - 50


def interpret_cci(score):
    """Provide interpretation of CCI score."""
    if score == 0:
        return "Low comorbidity burden. Expected 10-year mortality ~6%."
    elif score == 1:
        return "Low comorbidity burden. Expected 10-year mortality ~13%."
    elif score == 2:
        return "Moderate comorbidity burden. Expected 10-year mortality ~22%."
    elif score == 3:
        return "Moderate comorbidity burden. Expected 10-year mortality ~33%."
    elif score >= 4:
        return "High comorbidity burden. Expected 10-year mortality >50%."
    else:
        return "Unknown."


def safe_json_parse(result):
    """Safely parse JSON result from MCP queries."""
    if result is None:
        return []
    try:
        data = json.loads(str(result))
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "result" in data:
            inner = json.loads(str(data["result"]))
            if isinstance(inner, list):
                return inner
            return [inner]
        return [data]
    except (json.JSONDecodeError, TypeError):
        return []


async def main():
    parser = argparse.ArgumentParser(description="Charlson Comorbidity Index Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP Manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query diagnostic records
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, main_flag, diagnosis_time
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time
    """

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    diagnoses = safe_json_parse(diag_result)

    # Query visit records for age
    visit_query = f"""
    SELECT patient_age, patient_age_unit, major_diagnosis
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY admission_time DESC LIMIT 1
    """

    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": visit_query}
    )

    patient_age = None
    visit_data = safe_json_parse(visit_result)
    if visit_data and len(visit_data) > 0:
        patient_age = visit_data[0].get("patient_age")

    # Query creatinine
    creatinine_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
      AND (test_item_name ILIKE '%creatinine%' OR test_item_name ILIKE '%Scr%')
    ORDER BY report_time DESC LIMIT 5
    """

    creatinine_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": creatinine_query}
    )

    creatinine_value = None
    creatinine_unit = None
    cr_data = safe_json_parse(creatinine_result)
    if cr_data and len(cr_data) > 0:
        try:
            creatinine_value = float(cr_data[0].get("test_result", 0))
            creatinine_unit = cr_data[0].get("unit")
        except (ValueError, TypeError):
            pass

    await manager.cleanup()

    # ============ CCI CALCULATION ============

    components = {}
    total_comorbidity_score = 0

    # Track diabetes classification
    diabetes_with_complications = False

    # Check each diagnosis against CCI categories
    for diag in diagnoses:
        diag_code = diag.get("diagnosis_code", "").strip()
        diag_name = diag.get("diagnosis_name", "").strip()

        if not diag_code:
            continue

        for category, details in CCI_COMORBIDITY_MAP.items():
            points = details["points"]
            patterns = details["patterns"]

            for pattern in patterns:
                if re.fullmatch(pattern, diag_code):
                    # Handle diabetes mutual exclusivity
                    if category == "Diabetes with End-Organ Damage":
                        diabetes_with_complications = True
                    if category == "Diabetes without End-Organ Damage" and diabetes_with_complications:
                        continue

                    if category not in components:
                        components[category] = {
                            "points": points,
                            "diagnoses": [],
                        }
                    components[category]["diagnoses"].append({
                        "code": diag_code,
                        "name": diag_name,
                    })
                    total_comorbidity_score += points
                    break

    # Handle CKD separately
    ckd_found = False
    ckd_points = 0
    ckd_diagnoses = []

    for diag in diagnoses:
        diag_code = diag.get("diagnosis_code", "").strip()
        diag_name = diag.get("diagnosis_name", "").strip()
        if not diag_code:
            continue
        for pattern in CKD_CODE_PATTERNS:
            if re.fullmatch(pattern, diag_code):
                ckd_found = True
                ckd_diagnoses.append({"code": diag_code, "name": diag_name})
                break

    # Also check for ESRD/dialysis in diagnosis names
    esrd_found = False
    for diag in diagnoses:
        diag_name_lower = diag.get("diagnosis_name", "").lower()
        if "esrd" in diag_name_lower or "dialysis" in diag_name_lower:
            esrd_found = True
            break

    if ckd_found:
        if esrd_found:
            ckd_points = 4
        elif creatinine_value is not None:
            scr_mgdl = creatinine_value
            if creatinine_unit and "umol" in creatinine_unit.lower():
                scr_mgdl = creatinine_value / 88.4
            # Moderate-to-severe renal disease: creatinine >3 mg/dL = 2 points
            # For non-specific CKD with significantly elevated creatinine,
            # consider perioperative risk equivalent to moderate-severe disease
            if scr_mgdl > 3:
                ckd_points = 2
            elif scr_mgdl > 1.5:
                # Significant renal impairment for perioperative risk
                ckd_points = 2
            else:
                ckd_points = 0
        else:
            ckd_points = 0

    if ckd_found:
        detail_text = f"CKD"
        if esrd_found:
            detail_text += " with ESRD/dialysis"
        detail_text += f", creatinine {creatinine_value} {creatinine_unit} -> {ckd_points} points"
        components["Moderate/Severe Renal Disease / ESRD"] = {
            "points": ckd_points,
            "diagnoses": ckd_diagnoses,
            "detail": detail_text,
        }
        total_comorbidity_score += ckd_points

    # Add age component
    if patient_age is not None:
        age_pts = get_age_points(int(patient_age))
        if age_pts > 0:
            components["Age"] = {
                "points": age_pts,
                "detail": f"Age {patient_age} -> {age_pts} points (each decade above 50)",
            }
        total_age_score = age_pts
    else:
        total_age_score = 0

    total_cci = total_comorbidity_score + total_age_score

    # Prepare output
    output = {
        "patient_id": patient_id,
        "patient_age": patient_age,
        "creatinine": {"value": creatinine_value, "unit": creatinine_unit},
        "comorbidity_components": components,
        "total_comorbidity_score": total_comorbidity_score,
        "total_age_score": total_age_score,
        "cci_score": total_cci,
        "interpretation": interpret_cci(total_cci),
    }

    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())