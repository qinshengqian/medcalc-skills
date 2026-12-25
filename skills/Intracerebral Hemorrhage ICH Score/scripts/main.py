#!/usr/bin/env python3
"""
Intracerebral Hemorrhage (ICH) Score Calculator

Calculates the ICH Score to estimate 30-day mortality risk in patients
with intracerebral hemorrhage based on:
  - Glasgow Coma Scale (GCS) score
  - ICH volume (mL)
  - Intraventricular hemorrhage (IVH) presence
  - Infratentorial origin
  - Age (years)

The ICH Score is ONLY applicable to patients with confirmed intracerebral hemorrhage.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def safe_json_loads(val):
    """Safely parse JSON, returning None on failure."""
    if val is None:
        return None
    if isinstance(val, list):
        return val
    if not isinstance(val, str):
        return None
    val = val.strip()
    if not val:
        return None
    try:
        parsed = json.loads(val)
        if isinstance(parsed, list):
            return parsed
        return None
    except (json.JSONDecodeError, ValueError):
        return None


def extract_inner(mcp_result):
    """Extract inner result list from MCP SQL query response."""
    rows = safe_json_loads(mcp_result) if isinstance(mcp_result, str) else mcp_result
    if not rows or not isinstance(rows, list) or len(rows) == 0:
        return []
    row = rows[0]
    if "result" not in row or not row["result"]:
        return []
    inner = safe_json_loads(row["result"])
    if not inner or not isinstance(inner, list) or len(inner) == 0:
        return []
    return inner


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR database for patient data needed for ICH Score calculation."""
    data = {
        "age": None,
        "gcs": None,
        "ich_volume_ml": None,
        "intraventricular_hemorrhage": None,
        "infratentorial_origin": None,
        "has_hemorrhage": False,
        "ct_findings": None,
        "ct_conclusion": None,
    }

    # Query patient age from examination_report
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_age, patient_age_unit "
                "FROM examination_report "
                f"WHERE patient_id = '{patient_id}' "
                "AND patient_age IS NOT NULL "
                "LIMIT 1"
            )
        },
    )
    inner = extract_inner(age_result)
    if inner and len(inner) > 0:
        age_val = inner[0].get("patient_age")
        age_unit = inner[0].get("patient_age_unit", "years")
        if age_unit == "years" and age_val is not None:
            data["age"] = int(age_val)

    # Fallback: query visit_inpatient for age
    if data["age"] is None:
        visit_age_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    "SELECT patient_age, patient_age_unit "
                    "FROM visit_inpatient "
                    f"WHERE patient_id = '{patient_id}' "
                    "AND patient_age IS NOT NULL "
                    "LIMIT 1"
                )
            },
        )
        inner = extract_inner(visit_age_result)
        if inner and len(inner) > 0:
            age_val = inner[0].get("patient_age")
            age_unit = inner[0].get("patient_age_unit", "years")
            if age_unit == "years" and age_val is not None:
                data["age"] = int(age_val)

    # Query CT head findings
    ct_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT exam_findings, exam_conclusion, intact_exam_report "
                "FROM examination_report "
                f"WHERE patient_id = '{patient_id}' "
                "AND (exam_type ILIKE '%CT%' OR exam_item_name ILIKE '%CT%') "
                "AND (exam_item_name ILIKE '%head%' OR exam_item_name ILIKE '%brain%' "
                "OR exam_item_name ILIKE '%颅%' OR exam_item_name ILIKE '%Head%') "
                "ORDER BY exam_time DESC LIMIT 5"
            )
        },
    )
    ct_inner = extract_inner(ct_result)
    if ct_inner and len(ct_inner) > 0:
        # Iterate through all CT reports to find one with hemorrhage
        # Priority: use the CT report that shows hemorrhage (most recent with hemorrhage)
        hem_report_idx = None
        no_hem_report_idx = None

        no_hem_keywords = ["no acute intracranial hemorrhage", "no hemorrhage",
                           "no intracranial hemorrhage", "no intracerebral hemorrhage",
                           "no ich", "no bleed", "without hemorrhage"]
        yes_hem_keywords = ["intracerebral hemorrhage", "intraparenchymal hemorrhage",
                            "intracranial hemorrhage", "hemorrhage identified",
                            "acute hemorrhage", "hematoma"]
        # Note: removed standalone "ich" and "bleed" from yes_hem to reduce false positives

        for idx, ct_row in enumerate(ct_inner):
            findings = ct_row.get("exam_findings", "") or ""
            conclusion = ct_row.get("exam_conclusion", "") or ""
            intact = ct_row.get("intact_exam_report", "") or ""
            combined = f"{findings} {conclusion} {intact}".lower()

            has_no_hem = any(kw in combined for kw in no_hem_keywords)
            has_yes_hem = any(kw in combined for kw in yes_hem_keywords)

            if has_yes_hem and not has_no_hem:
                hem_report_idx = idx
                break  # Use the first (most recent) CT with hemorrhage
            elif not has_yes_hem:
                if no_hem_report_idx is None:
                    no_hem_report_idx = idx

        # Use hemorrhage report if found, otherwise use the first (most recent) report
        use_idx = hem_report_idx if hem_report_idx is not None else 0
        ct_row = ct_inner[use_idx]

        findings = ct_row.get("exam_findings", "") or ""
        conclusion = ct_row.get("exam_conclusion", "") or ""
        intact = ct_row.get("intact_exam_report", "") or ""
        data["ct_findings"] = findings
        data["ct_conclusion"] = conclusion

        combined_text = f"{findings} {conclusion} {intact}".lower()

        # Determine if ICH is present
        has_no_hem = any(kw in combined_text for kw in no_hem_keywords)
        has_yes_hem = any(kw in combined_text for kw in yes_hem_keywords)

        data["has_hemorrhage"] = has_yes_hem and not has_no_hem

        # Check for intraventricular hemorrhage
        no_ivh_keywords = ["no intraventricular hemorrhage", "no ivh",
                           "without intraventricular hemorrhage",
                           "no intraventricular extension",
                           "without intraventricular extension"]
        yes_ivh_keywords = ["intraventricular hemorrhage", "intraventricular extension",
                            "ivh", "blood in ventricles", "intraventricular blood"]

        has_no_ivh = any(kw in combined_text for kw in no_ivh_keywords)
        has_yes_ivh = any(kw in combined_text for kw in yes_ivh_keywords)

        data["intraventricular_hemorrhage"] = has_yes_ivh and not has_no_ivh

        # Check for infratentorial origin (with negative context handling)
        no_infra_keywords = ["no infratentorial", "without infratentorial",
                             "no cerebellar", "no brainstem",
                             "no posterior fossa hemorrhage"]
        yes_infra_keywords = ["infratentorial hemorrhage", "infratentorial bleed",
                              "infratentorial hematoma", "brainstem hemorrhage",
                              "cerebellar hemorrhage", "cerebellar hematoma",
                              "cerebellar bleed", "pons hemorrhage",
                              "posterior fossa hemorrhage"]

        has_no_infra = any(kw in combined_text for kw in no_infra_keywords)
        has_yes_infra = any(kw in combined_text for kw in yes_infra_keywords)
        data["infratentorial_origin"] = has_yes_infra and not has_no_infra

        # Try to extract ICH volume from text
        # Method 1: Compute ABC/2 from 3D dimensions (most accurate when available)
        dim3_patterns = [
            r'(\d+\.?\d*)\s*(?:cm|mm)?\s*[x×]\s*(\d+\.?\d*)\s*(?:cm|mm)?\s*[x×]\s*(\d+\.?\d*)\s*(?:cm|mm)',
        ]
        for dp in dim3_patterns:
            dim_match = re.search(dp, combined_text)
            if dim_match:
                a = float(dim_match.group(1))
                b = float(dim_match.group(2))
                c = float(dim_match.group(3))
                # ABC/2 formula: volume = (A * B * C) / 2 in cm → mL
                data["ich_volume_ml"] = round((a * b * c) / 2, 1)
                break

        # Method 2: Compute from 2D dimensions + craniocaudal/slice info
        if data["ich_volume_ml"] is None:
            dim2_pattern = r'(\d+\.?\d*)\s*(?:cm|mm)?\s*[x×]\s*(\d+\.?\d*)\s*(?:cm|mm)?'
            dim2_match = re.search(dim2_pattern, combined_text)
            if dim2_match:
                a_cm = float(dim2_match.group(1))
                b_cm = float(dim2_match.group(2))
                cc_match = re.search(r'(?:craniocaudal|cc|height|extent)[^\d]*(\d+\.?\d*)\s*(?:cm|mm)', combined_text)
                slice_match = re.search(r'(\d+)\s*(?:contiguous\s*)?(?:\d+\s*mm\s*)?slices?', combined_text)
                thickness_match = re.search(r'(\d+\.?\d*)\s*mm\s*slices?', combined_text)
                if cc_match:
                    c_cm = float(cc_match.group(1))
                    if c_cm > 20:  # likely mm, convert
                        c_cm = c_cm / 10
                    data["ich_volume_ml"] = round((a_cm * b_cm * c_cm) / 2, 1)
                elif slice_match and thickness_match:
                    n_slices = int(slice_match.group(1))
                    thickness_mm = float(thickness_match.group(1))
                    c_cm = (n_slices * thickness_mm) / 10
                    data["ich_volume_ml"] = round((a_cm * b_cm * c_cm) / 2, 1)
                elif slice_match:
                    n_slices = int(slice_match.group(1))
                    c_cm = n_slices * 0.5  # assume 5mm slices
                    data["ich_volume_ml"] = round((a_cm * b_cm * c_cm) / 2, 1)

        # Method 3: Direct volume in mL from text (fallback, less reliable)
        if data["ich_volume_ml"] is None:
            # Avoid matching threshold values like "greater than 30 mL"
            vol_patterns = [
                r'(?:volume|size)\s*(?:is|of|[:]|=)\s*(\d+\.?\d*)\s*(?:ml|mL|cc|cm3|cm³)',
                r'(?:approximately|approx|~|≈)\s*(\d+\.?\d*)\s*(?:ml|mL|cc|cm3|cm³)',
                r'(\d+\.?\d*)\s*(?:ml|mL|cc|cm3|cm³)[^\.]*(?:volume|hematoma)',
            ]
            for vp in vol_patterns:
                vol_match = re.search(vp, combined_text)
                if vol_match:
                    data["ich_volume_ml"] = float(vol_match.group(1))
                    break

    # Also check diagnostic records for hemorrhagic transformation
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT diagnosis_name, diagnosis_class_name FROM diagnostic_record "
                f"WHERE patient_id = '{patient_id}' "
                "AND (diagnosis_name ILIKE '%hemorrhag%' OR diagnosis_name ILIKE '%bleed%' "
                "OR diagnosis_name ILIKE '%hematoma%' OR diagnosis_name ILIKE '%ich%') "
                "ORDER BY diagnosis_time DESC LIMIT 5"
            )
        },
    )
    diag_inner = extract_inner(diag_result)
    if diag_inner and len(diag_inner) > 0:
        for d in diag_inner:
            diag_name = (d.get("diagnosis_name", "") or "").lower()
            hem_keywords = ["hemorrhagic transformation", "hemorrhagic conversion",
                            "intracerebral hemorrhage", "intracranial hemorrhage",
                            "parenchymal hematoma", "hematoma"]
            if any(kw in diag_name for kw in hem_keywords):
                data["has_hemorrhage"] = True
                break

    # Query for GCS from admission record physical examination
    gcs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT physical_examination, intact_physical_examination, present_illness "
                "FROM admission_record "
                f"WHERE patient_id = '{patient_id}' "
                "LIMIT 1"
            )
        },
    )
    gcs_inner = extract_inner(gcs_result)
    if gcs_inner and len(gcs_inner) > 0:
        pe = gcs_inner[0].get("physical_examination", "") or ""
        ipe = gcs_inner[0].get("intact_physical_examination", "") or ""
        pi = gcs_inner[0].get("present_illness", "") or ""
        combined = f"{pe} {ipe} {pi}".lower()

        # Look for GCS component notation first (e.g., "GCS E2 V1T M4" or "E2V1M4")
        gcs_comp_match = re.search(
            r'gcs[:\s]+e(\d+)\s*v(\d+)t?\s*m(\d+)', combined
        )
        if gcs_comp_match:
            e = int(gcs_comp_match.group(1))
            v = int(gcs_comp_match.group(2))
            m = int(gcs_comp_match.group(3))
            data["gcs"] = e + v + m
        elif re.search(r'glasgow coma scale[:\s]+e(\d+)\s*v(\d+)t?\s*m(\d+)', combined):
            gcs_comp_match2 = re.search(
                r'glasgow coma scale[:\s]+e(\d+)\s*v(\d+)t?\s*m(\d+)', combined
            )
            e = int(gcs_comp_match2.group(1))
            v = int(gcs_comp_match2.group(2))
            m = int(gcs_comp_match2.group(3))
            data["gcs"] = e + v + m
        # Look for explicit total GCS number
        elif re.search(r'gcs[:\s]*(\d+)', combined):
            gcs_match = re.search(r'gcs[:\s]*(\d+)', combined)
            data["gcs"] = int(gcs_match.group(1))
        elif re.search(r'glasgow coma scale[:\s]*(\d+)', combined):
            gcs_match2 = re.search(r'glasgow coma scale[:\s]*(\d+)', combined)
            data["gcs"] = int(gcs_match2.group(1))
        # Look for approx notation (e.g., "(approx 7)")
        elif re.search(r'\(approx(?:imately)?\s*(\d+)\)', combined):
            approx_match = re.search(r'\(approx(?:imately)?\s*(\d+)\)', combined)
            data["gcs"] = int(approx_match.group(1))
        else:
            # Infer GCS from clinical description
            if re.search(r'\balert\b|\bawake\b|\boriented\b', combined):
                if re.search(r'aphasia|dysarthria|speech difficulty', combined):
                    data["gcs"] = 14  # Alert but with speech impairment reduces verbal
                else:
                    data["gcs"] = 15
            elif re.search(r'lethargic|drowsy|somnolent', combined):
                data["gcs"] = 13
            elif re.search(r'stuporous|obtunded', combined):
                data["gcs"] = 8
            elif re.search(r'comatose|unresponsive', combined):
                data["gcs"] = 3

            # Handle acute decline with herniation signs
            if re.search(r'(?:acute|sudden)\s+(?:decline|deterioration|decompensation)', combined):
                if re.search(r'dilated\s+pupil|pupil\s+dilat|uncal\s+herniat|transtentorial\s+herniat|herniat', combined):
                    data["gcs"] = 7  # Estimated GCS with herniation
                    data["gcs_estimated"] = True
                elif re.search(r'mental\s+status\s+decline|consciousness\s+decline|worsening\s+mental', combined):
                    data["gcs"] = 9
                    data["gcs_estimated"] = True

    return data


def calculate_ich_score(gcs: int, ich_volume_ml: float,
                        intraventricular_hemorrhage: bool,
                        infratentorial_origin: bool,
                        age: int) -> dict:
    """Calculate the ICH Score."""
    score = 0
    details = {}

    # GCS component
    if gcs >= 13:
        gcs_points = 0
    elif gcs >= 5:
        gcs_points = 1
    else:  # GCS 3-4
        gcs_points = 2
    score += gcs_points
    details["gcs"] = {"value": gcs, "points": gcs_points,
                      "criteria": "13-15: 0 | 5-12: 1 | 3-4: 2"}

    # ICH Volume component
    vol_points = 1 if ich_volume_ml >= 30 else 0
    score += vol_points
    details["ich_volume"] = {"value_ml": ich_volume_ml, "points": vol_points,
                            "criteria": ">=30 mL: 1 | <30 mL: 0"}

    # Intraventricular Hemorrhage component
    ivh_points = 1 if intraventricular_hemorrhage else 0
    score += ivh_points
    details["intraventricular_hemorrhage"] = {"present": intraventricular_hemorrhage,
                                              "points": ivh_points,
                                              "criteria": "Yes: 1 | No: 0"}

    # Infratentorial Origin component
    infra_points = 1 if infratentorial_origin else 0
    score += infra_points
    details["infratentorial_origin"] = {"present": infratentorial_origin,
                                       "points": infra_points,
                                       "criteria": "Yes: 1 | No: 0"}

    # Age component
    age_points = 1 if age >= 80 else 0
    score += age_points
    details["age"] = {"value": age, "points": age_points,
                     "criteria": ">=80 years: 1 | <80 years: 0"}

    # Mortality estimate
    mortality_map = {
        0: "~0%",
        1: "~13%",
        2: "~26%",
        3: "~56%",
        4: "~71%",
        5: "~100%",
        6: "~100% (rarely observed)",
    }
    mortality = mortality_map.get(score, "N/A")

    return {
        "ich_score": score,
        "mortality_estimate": mortality,
        "component_details": details,
    }


async def main(patient_id: str):
    """Main function to calculate ICH Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Check if ICH is present
        if not data["has_hemorrhage"]:
            # Check if there's clinical evidence of hemorrhagic transformation
            # even if the initial CT doesn't show hemorrhage yet
            result = {
                "patient_id": patient_id,
                "ich_score": 0,
                "mortality_estimate": "N/A",
                "applicable": False,
                "reason": (
                    "The ICH Score is only applicable to patients with confirmed "
                    "intracerebral hemorrhage. Available CT findings indicate no acute "
                    "intracranial hemorrhage on the most recent CT report in the database. "
                    "If clinical deterioration suggests hemorrhagic transformation, "
                    "a repeat CT should be obtained and the ICH Score recalculated "
                    "once hemorrhage is confirmed."
                ),
                "ct_findings": data.get("ct_findings"),
                "ct_conclusion": data.get("ct_conclusion"),
                "component_details": {
                    "gcs": {"value": data.get("gcs"), "points": 0,
                            "note": "Score not applicable without confirmed ICH"},
                    "ich_volume": {"value_ml": 0, "points": 0,
                                   "note": "No ICH confirmed; volume set to 0"},
                    "intraventricular_hemorrhage": {"present": False, "points": 0,
                                                   "note": "Assess on repeat CT if hemorrhagic transformation suspected"},
                    "infratentorial_origin": {"present": False, "points": 0,
                                              "note": "Not infratentorial"},
                    "age": {"value": data.get("age"), "points": 0,
                            "note": "Score not applicable without confirmed ICH"},
                },
                "clinical_context": (
                    "Available imaging does not show intracerebral hemorrhage. "
                    "The ICH Score is designed for and validated only in "
                    "intracerebral hemorrhage. For ischemic stroke, the NIH Stroke "
                    "Scale (NIHSS) is the appropriate severity measure. "
                    "If the patient develops hemorrhagic transformation (e.g., after "
                    "thrombolysis), obtain a repeat CT and recalculate."
                ),
            }
            print(json.dumps(result, indent=2))
            return

        # If hemorrhage is confirmed, calculate ICH Score
        # Default missing values
        gcs = data.get("gcs") or 15
        ich_volume = data.get("ich_volume_ml") or 0.0
        ivh = data.get("intraventricular_hemorrhage", False)
        infra = data.get("infratentorial_origin", False)
        age = data.get("age") or 0

        result = calculate_ich_score(gcs, ich_volume, ivh, infra, age)
        result["patient_id"] = patient_id
        result["applicable"] = True

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate the Intracerebral Hemorrhage (ICH) Score"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for whom to calculate the ICH Score",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
