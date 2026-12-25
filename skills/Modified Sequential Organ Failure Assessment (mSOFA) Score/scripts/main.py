#!/usr/bin/env python3
"""
Modified Sequential Organ Failure Assessment (mSOFA) Score Calculator

Calculates mSOFA score for a given patient by querying the EHR database
and applying the mSOFA scoring criteria.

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


def extract_rows_from_mcp_result(mcp_result):
    """Extract data rows from MCP query result, handling various response formats."""
    if mcp_result is None:
        return []

    if isinstance(mcp_result, str):
        try:
            mcp_result = json.loads(mcp_result)
        except json.JSONDecodeError:
            return []

    if isinstance(mcp_result, list):
        if len(mcp_result) > 0:
            first_item = mcp_result[0]
            if isinstance(first_item, dict):
                if "result" in first_item:
                    inner = first_item["result"]
                    if isinstance(inner, list):
                        return inner
                    elif isinstance(inner, str):
                        try:
                            parsed = json.loads(inner)
                            if isinstance(parsed, list):
                                return parsed
                        except json.JSONDecodeError:
                            pass
                return mcp_result
        return []

    if isinstance(mcp_result, dict):
        if "result" in mcp_result:
            inner = mcp_result["result"]
            if isinstance(inner, list):
                return inner
        return [mcp_result]

    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, measure_time, temperature, heart_rate, pulse,
                   breathe, systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 5
            """
        }
    )
    vitals_rows = extract_rows_from_mcp_result(vitals_result)

    # Fetch laboratory results
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, test_item_name, test_result, unit,
                   normal_low, normal_high, abnormal_flag, comment, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )
    labs_rows = extract_rows_from_mcp_result(labs_result)

    # Fetch admission record for GCS, jaundice, SpO2, MAP
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, intact_physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 3
            """
        }
    )
    admit_rows = extract_rows_from_mcp_result(admit_result)

    # Check for vasopressor orders
    vaso_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, once_dose, dose_unit, frequency,
                   order_begin_time, order_state_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND (order_name ILIKE '%dopamine%' OR order_name ILIKE '%norepinephrine%'
                 OR order_name ILIKE '%epinephrine%' OR order_name ILIKE '%dobutamine%'
                 OR order_name ILIKE '%phenylephrine%' OR order_name ILIKE '%vasopressin%'
                 OR order_name ILIKE '%levophed%'
                 OR order_name ILIKE '%去甲肾上腺素%' OR order_name ILIKE '%多巴胺%'
                 OR order_name ILIKE '%肾上腺素%')
            ORDER BY order_begin_time DESC LIMIT 10
            """
        }
    )
    vaso_rows = extract_rows_from_mcp_result(vaso_result)

    await manager.cleanup()

    return {"vitals": vitals_rows, "labs": labs_rows, "admission": admit_rows, "vasopressors": vaso_rows}


def extract_number(s):
    """Extract numeric value from strings like '122 /min', '94 mmHg', '39.2 C'."""
    if s is None:
        return None
    s = str(s).strip()
    for unit in [" /min", " mmHg", " C", " %", " kg", " cm"]:
        s = s.replace(unit, "")
    s = s.strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse_vitals(vitals_data: list) -> dict:
    """Parse vital signs data into structured format."""
    vitals = {}
    if vitals_data and isinstance(vitals_data, list) and len(vitals_data) > 0:
        latest = vitals_data[0]
        if isinstance(latest, dict):
            vitals["systolic_bp"] = extract_number(latest.get("systolic_pressure"))
            vitals["diastolic_bp"] = extract_number(latest.get("diastolic_pressure"))
            vitals["heart_rate"] = extract_number(latest.get("heart_rate")) or extract_number(latest.get("pulse"))
            vitals["temperature"] = extract_number(latest.get("temperature"))
            vitals["respiratory_rate"] = extract_number(latest.get("breathe"))
    return vitals


def parse_labs(labs_data: list) -> dict:
    """Parse laboratory results into structured format."""
    labs = {}
    if labs_data and isinstance(labs_data, list):
        for item in labs_data:
            if isinstance(item, dict):
                test_name = item.get("test_item_name", "").strip()
                test_result = item.get("test_result")
                comment = item.get("comment", "") or ""

                try:
                    numeric_result = float(test_result)
                except (ValueError, TypeError):
                    numeric_result = None

                if "FiO2" in test_name or "FiO\u2082" in test_name:
                    labs["fio2"] = numeric_result / 100.0 if numeric_result and numeric_result > 1 else numeric_result
                elif "PaO2" in test_name or "PaO\u2082" in test_name:
                    labs["pao2"] = numeric_result
                elif "SpO2" in test_name or "SpO\u2082" in test_name or "oxygen saturation" in test_name.lower():
                    labs["spo2"] = numeric_result
                elif "Creatinine" in test_name:
                    labs["creatinine"] = numeric_result
                elif "Total bilirubin" in test_name or "Bilirubin" in test_name:
                    labs["bilirubin"] = numeric_result
                elif "Lactate" in test_name:
                    labs["lactate"] = numeric_result
                elif "Platelet" in test_name:
                    labs["platelets"] = numeric_result
                elif "INR" in test_name:
                    labs["inr"] = numeric_result

                # Check for jaundice in comments
                comment_lower = comment.lower()
                if "no scleral icterus" in comment_lower or "no jaundice" in comment_lower:
                    labs["jaundice"] = False
                elif "icterus" in comment_lower or "jaundice" in comment_lower:
                    labs["jaundice"] = True

                # Check for oxygen device info in comments
                if "nasal cannula" in comment_lower:
                    labs["oxygen_device"] = "nasal_cannula"
                    flow_match = re.search(r'(\d+)\s*L', comment)
                    if flow_match:
                        labs["oxygen_flow"] = float(flow_match.group(1))

    return labs


def extract_gcs_from_admission(admit_rows):
    """Extract GCS from admission record physical examination text."""
    if not admit_rows:
        return None
    for row in admit_rows:
        if not isinstance(row, dict):
            continue
        for field in ["physical_examination", "intact_physical_examination"]:
            text = row.get(field, "") or ""
            match = re.search(r'GCS\s*(\d+)', text, re.IGNORECASE)
            if match:
                return int(match.group(1))
            match = re.search(r'Glasgow[^\d]*(\d+)', text, re.IGNORECASE)
            if match:
                return int(match.group(1))
    return None


def extract_jaundice_from_admission(admit_rows):
    """Determine if jaundice/icterus is present from admission record."""
    if not admit_rows:
        return False
    for row in admit_rows:
        if not isinstance(row, dict):
            continue
        for field in ["physical_examination", "intact_physical_examination"]:
            text = row.get(field, "") or ""
            text_lower = text.lower()
            if re.search(r'\bicterus\b|\bjaundice\b|\bjaundiced\b', text_lower):
                if re.search(r'no\s+(scleral\s+)?icterus|no\s+jaundice|without\s+jaundice|without\s+icterus', text_lower):
                    return False
                return True
    return False


def extract_spo2_from_admission(admit_rows):
    """Extract SpO2 from admission record text."""
    if not admit_rows:
        return None
    for row in admit_rows:
        if not isinstance(row, dict):
            continue
        for field in ["physical_examination", "intact_physical_examination"]:
            text = row.get(field, "") or ""
            match = re.search(r'SpO2[^\d]*(\d+)', text, re.IGNORECASE)
            if match:
                return float(match.group(1))
            match = re.search(r'O2[^\w]*sat[^\d]*(\d+)', text, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def extract_oxygen_info_from_admission(admit_rows):
    """Extract oxygen device and flow rate from admission record text."""
    if not admit_rows:
        return None, None
    for row in admit_rows:
        if not isinstance(row, dict):
            continue
        for field in ["physical_examination", "intact_physical_examination"]:
            text = row.get(field, "") or ""
            text_lower = text.lower()
            # Look for nasal cannula with flow rate
            nc_match = re.search(r'(\d+)\s*L(?:/min)?\s*(?:nasal|nc|cannula)', text_lower)
            if not nc_match:
                nc_match = re.search(r'nasal\s*cannula[^\d]*(\d+)', text_lower)
            if nc_match:
                return "nasal_cannula", float(nc_match.group(1))
            # Look for simple mask
            if 'simple mask' in text_lower or 'face mask' in text_lower:
                return "simple_mask", None
            # Look for non-rebreather
            if 'non-rebreather' in text_lower or 'nonrebreather' in text_lower or 'nrb' in text_lower:
                return "non_rebreather", None
            # Look for venturi mask
            if 'venturi' in text_lower:
                return "venturi_mask", None
    return None, None


def extract_map_from_admission(admit_rows):
    """Extract documented MAP from admission record."""
    if not admit_rows:
        return None
    for row in admit_rows:
        if not isinstance(row, dict):
            continue
        for field in ["physical_examination", "intact_physical_examination"]:
            text = row.get(field, "") or ""
            match = re.search(r'MAP[^\d]*(\d+)', text, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def assess_vasopressors(vaso_rows):
    """Assess vasopressor usage and return category."""
    if not vaso_rows:
        return "none"

    max_category = "none"
    category_rank = {
        "none": 0, "dobutamine_any": 2, "dopamine_leq5": 2,
        "dopamine_gt5": 3, "epinephrine_leq01": 3, "norepinephrine_leq01": 3,
        "dopamine_gt15": 4, "epinephrine_gt01": 4, "norepinephrine_gt01": 4
    }

    for row in vaso_rows:
        if not isinstance(row, dict):
            continue
        order_name = (row.get("order_name", "") or "").lower()
        dose = row.get("once_dose")
        state = row.get("order_state_name", "")
        if state and "cancel" in state.lower():
            continue

        try:
            dose_val = float(dose) if dose else None
        except (ValueError, TypeError):
            dose_val = None

        cat = "none"
        if "norepinephrine" in order_name or "levophed" in order_name:
            cat = "norepinephrine_gt01" if (dose_val and dose_val > 0.1) else "norepinephrine_leq01"
        elif "epinephrine" in order_name:
            cat = "epinephrine_gt01" if (dose_val and dose_val > 0.1) else "epinephrine_leq01"
        elif "dopamine" in order_name:
            if dose_val:
                if dose_val > 15: cat = "dopamine_gt15"
                elif dose_val > 5: cat = "dopamine_gt5"
                else: cat = "dopamine_leq5"
            else:
                cat = "dopamine_leq5"
        elif "dobutamine" in order_name:
            cat = "dobutamine_any"

        if category_rank.get(cat, 0) > category_rank.get(max_category, 0):
            max_category = cat

    return max_category


def estimate_fio2(oxygen_device=None, oxygen_flow=None, reported_fio2=None):
    """Estimate FiO2 from oxygen delivery device and flow rate."""
    if reported_fio2 is not None:
        return reported_fio2

    if oxygen_device == "nasal_cannula" and oxygen_flow is not None:
        return 0.24 + 0.04 * oxygen_flow

    return 0.21


def estimate_spo2_from_pao2(pao2):
    """Estimate SpO2 from PaO2 using the oxyhemoglobin dissociation curve."""
    if pao2 >= 100:
        return 100.0
    elif pao2 >= 60:
        return 90.0 + (pao2 - 60) * (8.0 / 40.0)
    elif pao2 >= 40:
        return 75.0 + (pao2 - 40) * (15.0 / 20.0)
    else:
        return max(50.0, 75.0 - (40 - pao2) * 1.25)


def calculate_respiratory_score(spo2_fio2_ratio):
    """Calculate respiratory component score based on SpO2/FiO2 ratio."""
    if spo2_fio2_ratio is None:
        return 0
    if spo2_fio2_ratio > 400:
        return 0
    elif spo2_fio2_ratio > 315:
        return 1
    elif spo2_fio2_ratio > 235:
        return 2
    elif spo2_fio2_ratio > 150:
        return 3
    else:
        return 4


def calculate_liver_score(jaundice):
    """Calculate liver component score based on jaundice presence."""
    return 3 if jaundice else 0


def calculate_cardiovascular_score(map_value, vasopressor_cat):
    """Calculate cardiovascular component score based on MAP and vasopressors."""
    vaso_scores = {
        "none": 0, "dobutamine_any": 2, "dopamine_leq5": 2,
        "dopamine_gt5": 3, "epinephrine_leq01": 3, "norepinephrine_leq01": 3,
        "dopamine_gt15": 4, "epinephrine_gt01": 4, "norepinephrine_gt01": 4
    }
    vaso_score = vaso_scores.get(vasopressor_cat, 0)
    if vaso_score > 0:
        return vaso_score
    if map_value is not None and map_value < 70:
        return 1
    return 0


def calculate_cns_score(gcs):
    """Calculate CNS component score based on GCS."""
    if gcs is None:
        return 0
    if gcs >= 15:
        return 0
    elif gcs >= 13:
        return 1
    elif gcs >= 10:
        return 2
    elif gcs >= 6:
        return 3
    else:
        return 4


def calculate_renal_score(creatinine):
    """Calculate renal component score based on creatinine (mg/dL)."""
    if creatinine is None:
        return 0
    if creatinine < 1.2:
        return 0
    elif creatinine <= 1.9:
        return 1
    elif creatinine <= 3.4:
        return 2
    elif creatinine <= 4.9:
        return 3
    else:
        return 4


def calculate_map(systolic, diastolic):
    """Calculate Mean Arterial Pressure."""
    return (systolic + 2 * diastolic) / 3


async def calculate_msofa(patient_id: str) -> dict:
    """Main function to calculate mSOFA score for a patient."""

    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    # Parse data
    vitals = parse_vitals(data.get("vitals", []))
    labs = parse_labs(data.get("labs", []))
    admit_rows = data.get("admission", [])
    vaso_rows = data.get("vasopressors", [])

    # === RESPIRATORY ===
    spo2 = labs.get("spo2")
    pao2 = labs.get("pao2")

    # Try admission record for SpO2
    if spo2 is None:
        spo2 = extract_spo2_from_admission(admit_rows)

    if spo2 is None and pao2 is not None:
        spo2 = estimate_spo2_from_pao2(pao2)
        spo2_source = f"Estimated from PaO2={pao2} mmHg"
    elif spo2 is not None:
        spo2_source = "Direct measurement"
    else:
        spo2 = 90.0
        spo2_source = "Default assumption (no data)"

    # Get FiO2 - check labs first, then admission record
    oxygen_device = labs.get("oxygen_device")
    oxygen_flow = labs.get("oxygen_flow")
    if oxygen_device is None:
        oxygen_device, oxygen_flow = extract_oxygen_info_from_admission(admit_rows)
    fio2 = estimate_fio2(
        oxygen_device=oxygen_device,
        oxygen_flow=oxygen_flow,
        reported_fio2=labs.get("fio2")
    )

    spo2_fio2_ratio = spo2 / fio2 if fio2 > 0 else 0
    respiratory_score = calculate_respiratory_score(spo2_fio2_ratio)

    # === LIVER ===
    jaundice = labs.get("jaundice")
    if jaundice is None:
        jaundice = extract_jaundice_from_admission(admit_rows)
    else:
        jaundice = bool(jaundice)
    bilirubin = labs.get("bilirubin")
    liver_score = calculate_liver_score(jaundice)

    # === CARDIOVASCULAR ===
    systolic = vitals.get("systolic_bp")
    diastolic = vitals.get("diastolic_bp")
    map_value = extract_map_from_admission(admit_rows)
    if map_value is None:
        if systolic is not None and diastolic is not None:
            map_value = calculate_map(systolic, diastolic)
        elif systolic is not None:
            map_value = systolic * 2 / 3

    vasopressor_cat = assess_vasopressors(vaso_rows)
    cardiovascular_score = calculate_cardiovascular_score(map_value, vasopressor_cat)
    vasopressor_desc = "None" if vasopressor_cat == "none" else vasopressor_cat

    # === CNS ===
    gcs = extract_gcs_from_admission(admit_rows)
    if gcs is None:
        gcs = 15
    cns_score = calculate_cns_score(gcs)

    # === RENAL ===
    creatinine = labs.get("creatinine", 0.0)
    renal_score = calculate_renal_score(creatinine) if creatinine else 0

    # === TOTAL ===
    msofa_total = respiratory_score + liver_score + cardiovascular_score + cns_score + renal_score

    result = {
        "patient_id": patient_id,
        "mSOFA_total_score": msofa_total,
        "components": {
            "respiratory": {
                "score": respiratory_score,
                "SpO2": spo2,
                "SpO2_source": spo2_source,
                "FiO2": fio2,
                "SpO2_FiO2_ratio": round(spo2_fio2_ratio, 1),
                "PaO2": pao2
            },
            "liver": {
                "score": liver_score,
                "jaundice_present": jaundice,
                "total_bilirubin": bilirubin
            },
            "cardiovascular": {
                "score": cardiovascular_score,
                "MAP": round(map_value, 1) if map_value else None,
                "SBP": systolic,
                "DBP": diastolic,
                "vasopressors": vasopressor_desc
            },
            "CNS": {
                "score": cns_score,
                "GCS": gcs
            },
            "renal": {
                "score": renal_score,
                "creatinine_mg_dL": creatinine
            }
        },
        "interpretation": interpret_msofa(msofa_total)
    }

    return result


def interpret_msofa(score):
    """Provide clinical interpretation of mSOFA score."""
    if score == 0:
        return "No organ dysfunction. Very low mortality risk."
    elif score <= 5:
        return "Mild organ dysfunction. Low to moderate mortality risk. Close monitoring recommended."
    elif score <= 9:
        return "Moderate organ dysfunction. Significant mortality risk. ICU-level care should be considered."
    elif score <= 14:
        return "Severe organ dysfunction. High mortality risk. ICU admission strongly recommended."
    else:
        return "Very severe organ dysfunction. Very high mortality risk. Aggressive ICU care required."


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Modified Sequential Organ Failure Assessment (mSOFA) Score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for mSOFA calculation"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_msofa(args.patient_id))

    print("\n" + "=" * 60)
    print("MODIFIED SEQUENTIAL ORGAN FAILURE ASSESSMENT (mSOFA) SCORE")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print(f"\nmSOFA Total Score: {result['mSOFA_total_score']}")
    print("-" * 60)

    # Respiratory
    resp = result['components']['respiratory']
    print(f"\n1. RESPIRATORY (Score: {resp['score']}/4)")
    print(f"   SpO2: {resp['SpO2']:.0f}% ({resp['SpO2_source']})")
    print(f"   FiO2: {resp['FiO2']:.2f}")
    print(f"   SpO2/FiO2 Ratio: {resp['SpO2_FiO2_ratio']}")
    if resp.get('PaO2'):
        print(f"   PaO2: {resp['PaO2']} mmHg (reference for SpO2 estimation)")

    # Liver
    liv = result['components']['liver']
    print(f"\n2. LIVER (Score: {liv['score']}/3)")
    print(f"   Jaundice/Scleral Icterus: {'Present' if liv['jaundice_present'] else 'Absent'}")
    if liv.get('total_bilirubin'):
        print(f"   Total Bilirubin: {liv['total_bilirubin']} mg/dL (for reference; mSOFA uses clinical jaundice only)")

    # Cardiovascular
    cv = result['components']['cardiovascular']
    print(f"\n3. CARDIOVASCULAR (Score: {cv['score']}/4)")
    if cv.get('MAP'):
        print(f"   MAP: {cv['MAP']} mmHg")
    if cv.get('SBP'):
        print(f"   SBP: {cv['SBP']} mmHg")
    if cv.get('DBP'):
        print(f"   DBP: {cv['DBP']} mmHg")
    print(f"   Vasopressors: {cv['vasopressors']}")

    # CNS
    cns = result['components']['CNS']
    print(f"\n4. CNS (Score: {cns['score']}/4)")
    print(f"   GCS: {cns['GCS']}")

    # Renal
    ren = result['components']['renal']
    print(f"\n5. RENAL (Score: {ren['score']}/4)")
    print(f"   Creatinine: {ren['creatinine_mg_dL']} mg/dL")

    print("\n" + "=" * 60)
    print(f"INTERPRETATION: {result['interpretation']}")
    print("=" * 60)

    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
