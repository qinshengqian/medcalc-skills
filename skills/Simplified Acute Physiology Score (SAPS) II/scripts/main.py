#!/usr/bin/env python3
"""
Simplified Acute Physiology Score (SAPS) II Calculator

Estimates in-hospital mortality probability for ICU patients based on
17 physiological variables, chronic health status, and admission type.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import re

from mymcp.manager import MCPManager


def extract_sql_results(raw_response):
    """Extract the result list from the SQL response format."""
    if isinstance(raw_response, str):
        try:
            raw_response = json.loads(raw_response)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(raw_response, list):
        # Format: [{"sql_id": 0, "result": [...]}]
        if len(raw_response) > 0 and isinstance(raw_response[0], dict):
            if "result" in raw_response[0]:
                return raw_response[0]["result"]
        return raw_response
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics and admission type
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.birth_date, pi.gender,
                   vi.patient_age, vi.admission_way
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 5;
            """
        },
    )
    demographics = extract_sql_results(demo_result)

    # Get vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, heart_rate, pulse, systolic_pressure,
                   diastolic_pressure, temperature, breathe, urine_volume
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 20;
            """
        },
    )
    vitals = extract_sql_results(vitals_result)

    # Get laboratory results
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 100;
            """
        },
    )
    labs = extract_sql_results(labs_result)

    # Get admission record for chronic disease and admission type info
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, admission_dept_name, past_medical_history,
                   admission_diagnosis, initial_diagnosis, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            LIMIT 5;
            """
        },
    )
    admissions = extract_sql_results(admit_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "vitals": vitals,
        "labs": labs,
        "admissions": admissions,
    }


def parse_numeric(value) -> float:
    """Extract numeric value from a string like '128/min' or '86' or '38.7 C'."""
    if value is None:
        return None
    match = re.match(r"^([\d.]+)", str(value).strip())
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


def extract_data(raw: dict) -> dict:
    """Extract and organize patient data from raw database results."""
    data = {}

    # Demographics
    demos = raw.get("demographics", [])
    if demos and len(demos) > 0:
        d = demos[0]
        data["age"] = d.get("patient_age")
        data["admission_way"] = d.get("admission_way", "")

    # Vital signs - take worst values (first entry is most recent)
    vitals = raw.get("vitals", [])
    if vitals and len(vitals) > 0:
        v = vitals[0]
        data["heart_rate"] = parse_numeric(v.get("heart_rate") or v.get("pulse"))
        data["systolic_bp"] = parse_numeric(v.get("systolic_pressure"))
        data["temperature"] = parse_numeric(v.get("temperature"))
        data["respiratory_rate"] = parse_numeric(v.get("breathe"))
        data["urine_output"] = parse_numeric(v.get("urine_volume"))

    # Labs - build a lookup dictionary by test_item_name (lowercase)
    lab_list = raw.get("labs", [])
    lab_dict = {}
    for lab in lab_list:
        name = lab.get("test_item_name", "").lower().strip()
        val = lab.get("test_result")
        unit = lab.get("unit", "")
        try:
            lab_dict[name] = {"value": float(val), "unit": unit}
        except (ValueError, TypeError):
            pass

    # Map lab names to SAPS II variables
    lab_mapping = {
        "bun": ["bun", "urea nitrogen", "blood urea nitrogen"],
        "sodium": ["sodium", "na", "na+"],
        "potassium": ["potassium", "k", "k+"],
        "bicarbonate": ["bicarbonate", "hco3", "hco3-", "bicarbonate (co2)"],
        "bilirubin": ["bilirubin, total", "total bilirubin", "bilirubin", "tbil"],
        "wbc": ["wbc", "white blood cell", "white blood cell count"],
        "creatinine": ["creatinine", "cr"],
        "pao2": ["pao2", "pao2 (arterial)", "oxygen pressure"],
        "paco2": ["paco2", "paco2 (arterial)"],
        "ph": ["ph", "ph (arterial)"],
        "platelets": ["platelets", "platelet count", "plt"],
        "fio2": ["fio2", "fio2 (at sampling)", "fio2 (at sample)", "fi o2"],
        "albumin": ["albumin"],
    }

    for key, aliases in lab_mapping.items():
        for alias in aliases:
            if alias in lab_dict:
                data[key] = lab_dict[alias]["value"]
                data[key + "_unit"] = lab_dict[alias]["unit"]
                break

    # Admission type determination
    admissions = raw.get("admissions", [])
    data["chronic_disease"] = None
    data["admission_type"] = "Medical"  # default

    if admissions and len(admissions) > 0:
        a = admissions[0]
        adm_way = str(a.get("admission_way", "") or data.get("admission_way", "")).lower()
        adm_dept = str(a.get("admission_dept_name", "")).lower()
        if "emergency" in adm_way or "emergency" in adm_dept or "ed" in adm_dept:
            data["admission_type"] = "Medical"

        # Check for chronic diseases in past medical history and document content
        pmh = str(a.get("past_medical_history", "") or "").lower()
        doc = str(a.get("document_content", "") or "").lower()
        combined = pmh + " " + doc

        if "metastatic" in combined or "metastatic cancer" in combined:
            data["chronic_disease"] = "Metastatic cancer"
        elif "hematologic malignancy" in combined or "leukemia" in combined or "lymphoma" in combined:
            data["chronic_disease"] = "Hematologic malignancy"
        elif "aids" in combined or ("hiv" in combined and "hiv negative" not in combined):
            data["chronic_disease"] = "AIDS"

    # GCS estimation from clinical notes
    data["gcs"] = 15  # Default to normal if not documented
    if admissions and len(admissions) > 0:
        a = admissions[0]
        doc = str(a.get("document_content", "") or a.get("intact_physical_examination", "") or "")
        # Match patterns like "GCS ~13-14", "GCS 13", "GCS of 8"
        gcs_match = re.search(r"gcs\s*[~≈]?\s*(\d+)\s*-?\s*(\d+)?", doc, re.IGNORECASE)
        if gcs_match:
            # If a range like "13-14", use the lower value (worst)
            gcs_val = int(gcs_match.group(1))
            data["gcs"] = gcs_val
        else:
            # Check for confusion / AMS / altered mental status indicators
            # These typically correspond to GCS 13-14 (mild alteration)
            combined_text = doc.lower()
            ams_keywords = ["confusion", "confused", "altered mental status", "ams",
                           "lethargic", "somnolent", "obtunded", "delirium",
                           "agitated", "disoriented", "decreased consciousness"]
            for kw in ams_keywords:
                if kw in combined_text:
                    data["gcs"] = 13  # Conservative estimate for documented AMS/confusion
                    break

    # PaO2/FiO2 calculation (patient on mechanical ventilation)
    if "pao2" in data:
        pao2 = data["pao2"]
        fio2 = None
        # Check laboratory results for FiO2 first (most reliable source)
        for alias in ["fio2", "fio2 (at sampling)", "fio2 (at sample)", "fi o2"]:
            if alias in lab_dict:
                try:
                    fio2_val = float(lab_dict[alias]["value"])
                    if fio2_val > 0:
                        fio2 = fio2_val
                        break
                except (ValueError, TypeError):
                    pass
        # Fallback: check document content for FiO2 information
        if fio2 is None and admissions and len(admissions) > 0:
            doc = str(admissions[0].get("document_content", "") or "")
            fio2_match = re.search(r"fio2\s*[=:\s]?\s*([\d.]+)", doc, re.IGNORECASE)
            if fio2_match:
                try:
                    fio2_val = float(fio2_match.group(1))
                    if fio2_val > 0:
                        fio2 = fio2_val
                except ValueError:
                    pass
        # Default FiO2 for intubated patients if still not found
        if fio2 is None:
            fio2 = 1.0
        data["pao2_fio2"] = pao2 / fio2 if fio2 > 0 else None
        data["on_mechanical_ventilation"] = True
    else:
        data["pao2_fio2"] = None
        data["on_mechanical_ventilation"] = False

    return data


def calculate_saps_ii(data: dict) -> dict:
    """
    Calculate the SAPS II score and predicted mortality.

    SAPS II variables and their point assignments based on
    Le Gall et al. JAMA 1993;270:2957-2963.
    """
    score = 0
    details = {}

    # 1. Age
    age = data.get("age")
    if age is not None:
        try:
            age = int(age)
        except (ValueError, TypeError):
            age = None
    if age is not None:
        if age < 40:
            pts = 0
        elif 40 <= age <= 59:
            pts = 7
        elif 60 <= age <= 69:
            pts = 12
        elif 70 <= age <= 74:
            pts = 15
        elif 75 <= age <= 79:
            pts = 16
        else:
            pts = 18
        score += pts
        details["age"] = {"value": age, "points": pts}
    else:
        details["age"] = {"value": None, "points": 0}

    # 2. Heart rate
    hr = data.get("heart_rate")
    if hr is not None:
        if hr < 40:
            pts = 11
        elif 40 <= hr <= 69:
            pts = 2
        elif 70 <= hr <= 119:
            pts = 0
        elif 120 <= hr <= 159:
            pts = 4
        else:
            pts = 7
        score += pts
        details["heart_rate"] = {"value": hr, "points": pts}
    else:
        details["heart_rate"] = {"value": None, "points": 0}

    # 3. Systolic BP
    sbp = data.get("systolic_bp")
    if sbp is not None:
        if sbp < 70:
            pts = 13
        elif 70 <= sbp <= 99:
            pts = 5
        elif 100 <= sbp <= 199:
            pts = 0
        else:
            pts = 2
        score += pts
        details["systolic_bp"] = {"value": sbp, "points": pts}
    else:
        details["systolic_bp"] = {"value": None, "points": 0}

    # 4. Temperature >= 39 C
    temp = data.get("temperature")
    if temp is not None:
        pts = 3 if temp >= 39.0 else 0
        score += pts
        details["temperature"] = {"value": temp, "points": pts}
    else:
        details["temperature"] = {"value": None, "points": 0}

    # 5. GCS
    gcs = data.get("gcs")
    if gcs is not None:
        if 14 <= gcs <= 15:
            pts = 0
        elif 11 <= gcs <= 13:
            pts = 5
        elif 9 <= gcs <= 10:
            pts = 7
        elif 6 <= gcs <= 8:
            pts = 13
        else:
            pts = 26
        score += pts
        details["gcs"] = {"value": gcs, "points": pts}
    else:
        details["gcs"] = {"value": None, "points": 0}

    # 6. PaO2/FiO2 (only if on mechanical ventilation or CPAP)
    pf_ratio = data.get("pao2_fio2")
    on_mv = data.get("on_mechanical_ventilation", False)
    if on_mv and pf_ratio is not None:
        if pf_ratio < 100:
            pts = 11
        elif 100 <= pf_ratio < 200:
            pts = 9
        else:
            pts = 6
        score += pts
        details["pao2_fio2"] = {"value": round(pf_ratio, 1), "points": pts, "on_mv": True}
    else:
        details["pao2_fio2"] = {"value": None, "points": 0, "on_mv": False}

    # 7. BUN (mg/dL)
    bun = data.get("bun")
    if bun is not None:
        bun_unit = data.get("bun_unit", "").lower()
        # Convert mmol/L to mg/dL if needed (1 mmol/L urea = 2.8 mg/dL BUN equivalent)
        if "mmol" in bun_unit:
            bun = bun * 2.8
        if bun < 28:
            pts = 0
        elif 28 <= bun <= 83:
            pts = 6
        else:
            pts = 10
        score += pts
        details["bun"] = {"value": bun, "points": pts}
    else:
        details["bun"] = {"value": None, "points": 0}

    # 8. Urine output (mL/day)
    uo = data.get("urine_output")
    if uo is not None:
        if uo < 500:
            pts = 11
        elif 500 <= uo < 1000:
            pts = 4
        else:
            pts = 0
        score += pts
        details["urine_output"] = {"value": uo, "points": pts}
    else:
        details["urine_output"] = {"value": None, "points": 0}

    # 9. Sodium
    na = data.get("sodium")
    if na is not None:
        if na < 125:
            pts = 5
        elif 125 <= na <= 144:
            pts = 0
        else:
            pts = 1
        score += pts
        details["sodium"] = {"value": na, "points": pts}
    else:
        details["sodium"] = {"value": None, "points": 0}

    # 10. Potassium
    k = data.get("potassium")
    if k is not None:
        if k < 3.0:
            pts = 3
        elif 3.0 <= k <= 4.9:
            pts = 0
        else:
            pts = 3
        score += pts
        details["potassium"] = {"value": k, "points": pts}
    else:
        details["potassium"] = {"value": None, "points": 0}

    # 11. Bicarbonate
    bicarb = data.get("bicarbonate")
    if bicarb is not None:
        if bicarb < 15:
            pts = 6
        elif 15 <= bicarb <= 19:
            pts = 3
        else:
            pts = 0
        score += pts
        details["bicarbonate"] = {"value": bicarb, "points": pts}
    else:
        details["bicarbonate"] = {"value": None, "points": 0}

    # 12. Bilirubin
    bili = data.get("bilirubin")
    if bili is not None:
        bili_unit = data.get("bilirubin_unit", "").lower()
        # Convert umol/L to mg/dL if needed (1 mg/dL = 17.1 umol/L)
        if "umol" in bili_unit or "\u00b5mol" in bili_unit:
            bili = bili / 17.1
        if bili < 4.0:
            pts = 0
        elif 4.0 <= bili <= 5.9:
            pts = 4
        else:
            pts = 9
        score += pts
        details["bilirubin"] = {"value": bili, "points": pts}
    else:
        details["bilirubin"] = {"value": None, "points": 0}

    # 13. WBC
    wbc = data.get("wbc")
    if wbc is not None:
        if wbc < 1.0:
            pts = 12
        elif 1.0 <= wbc <= 19.9:
            pts = 0
        else:
            pts = 3
        score += pts
        details["wbc"] = {"value": wbc, "points": pts}
    else:
        details["wbc"] = {"value": None, "points": 0}

    # 14. Chronic disease
    chronic = data.get("chronic_disease")
    if chronic == "Metastatic cancer":
        pts = 9
    elif chronic == "Hematologic malignancy":
        pts = 10
    elif chronic == "AIDS":
        pts = 17
    else:
        pts = 0
    score += pts
    details["chronic_disease"] = {"value": chronic or "None", "points": pts}

    # 15. Admission type
    adm_type = data.get("admission_type", "Medical")
    if adm_type == "Scheduled surgical":
        pts = 0
    elif adm_type == "Medical":
        pts = 6
    elif adm_type == "Unscheduled surgical":
        pts = 8
    else:
        pts = 6  # Default to medical
    score += pts
    details["admission_type"] = {"value": adm_type, "points": pts}

    # Calculate predicted mortality using the SAPS II logistic regression equation
    # From Le Gall et al. JAMA 1993: logit = -7.7631 + 0.1074 * SAPS_score
    logit = -7.7631 + 0.1074 * score
    mortality_prob = math.exp(logit) / (1 + math.exp(logit))
    mortality_prob = max(0.0, min(1.0, mortality_prob))

    return {
        "saps_ii_score": score,
        "mortality_probability": round(mortality_prob * 100, 1),
        "details": details,
    }


async def main_async(patient_id: str):
    """Main async function."""
    raw_data = await fetch_patient_data(patient_id)
    extracted = extract_data(raw_data)
    result = calculate_saps_ii(extracted)

    print(f"\n{'='*60}")
    print(f"SAPS II Score for Patient {patient_id}")
    print(f"{'='*60}")
    print(f"\nComponent Breakdown:")
    print(f"{'-'*60}")
    for var, info in result["details"].items():
        val = info["value"]
        pts = info["points"]
        label = var.replace("_", " ").title()
        val_str = f"{val}" if val is not None else "N/A"
        print(f"  {label:25s}: {val_str:>8} -> {pts:+d} points")
    print(f"{'-'*60}")
    print(f"  {'TOTAL SAPS II SCORE':25s}: {result['saps_ii_score']:>8}")
    print(f"\n  Predicted In-Hospital Mortality: {result['mortality_probability']:.1f}%")
    print(f"{'='*60}")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate SAPS II Score for ICU mortality prediction"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database",
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()