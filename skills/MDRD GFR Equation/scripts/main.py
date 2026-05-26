#!/usr/bin/env python3
"""
MDRD GFR Equation Calculator

Estimates glomerular filtration rate (GFR) using the 4-variable MDRD
(Modification of Diet in Renal Disease) equation based on serum creatinine,
age, sex, and race.

Uses stable baseline creatinine (from outpatient/admission records) for
CKD staging when available, as MDRD is not validated for AKI/non-steady-state.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def unwrap_sql_result(raw_result) -> list:
    """Unwrap MCP SQL executor result format."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw_result

    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except json.JSONDecodeError:
            return []

    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, str):
            try:
                first = json.loads(first)
                parsed[0] = first
            except json.JSONDecodeError:
                return parsed
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner
        else:
            return parsed
    return parsed if isinstance(parsed, list) else []


def extract_baseline_cr_from_text(text):
    """Extract outpatient baseline creatinine from admission record text."""
    if not text:
        return None
    patterns = [
        r'prior\s+baseline\s+\w+\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        r'baseline\s+\w+\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        r'creatinine\s+from\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL\s+baseline',
        r'from\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL\s+baseline',
        r'prior\s+\w+\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        r'outpatient\s+baseline\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        r'baseline\s+creatinine\s+per\s+prior\s+records\s*(\d+\.?\d*)\s*mg/dL',
        r'baseline\s+creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        r'outpatient.*?creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL',
        r'creatinine\s*[~≈]?\s*(\d+\.?\d*)\s*mg/dL\s+baseline',
        r'from\s+baseline\s+(\d+\.?\d*)\s*mg/dL',
        r'creatinine.*?baseline.*?(\d+\.?\d*)\s*mg/dL',
        r'baseline\s+of\s*(\d+\.?\d*)\s*mg/dL',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue
    return None


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient demographics, lab data, and baseline creatinine from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_age, patient_age_unit, gender
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC
            LIMIT 1
            """
        },
    )
    demographics = unwrap_sql_result(demo_result)

    creatinine_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_result, unit, report_time, comment
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN ('Creatinine', 'Creatinine, Serum', 'Creatinine, Plasma')
              AND is_valid IS DISTINCT FROM FALSE
            ORDER BY report_time ASC
            """
        },
    )
    creatinine_data = unwrap_sql_result(creatinine_result)

    race_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT ethnicity
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        },
    )
    race_data = unwrap_sql_result(race_result)

    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT present_illness, accessory_examination, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            LIMIT 1
            """
        },
    )
    admission_data = unwrap_sql_result(admission_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "creatinine_data": creatinine_data,
        "race_data": race_data,
        "admission_data": admission_data,
    }


def calculate_mdrd_gfr(
    Scr: float, age: int, is_female: bool, is_black: bool
) -> dict:
    """
    Calculate GFR using the 4-variable MDRD equation.

    GFR = 175 x Scr^(-1.154) x Age^(-0.203) x [0.742 if female] x [1.212 if Black]
    """
    GFR = 175 * (Scr ** -1.154) * (age ** -0.203)

    if is_female:
        GFR *= 0.742
    if is_black:
        GFR *= 1.212

    if GFR >= 90:
        stage = "G1 (Normal or high)"
    elif GFR >= 60:
        stage = "G2 (Mildly decreased)"
    elif GFR >= 45:
        stage = "G3a (Mildly to moderately decreased)"
    elif GFR >= 30:
        stage = "G3b (Moderately to severely decreased)"
    elif GFR >= 15:
        stage = "G4 (Severely decreased)"
    else:
        stage = "G5 (Kidney failure)"

    return {
        "gfr": round(GFR, 2),
        "ckd_stage": stage,
        "is_female": is_female,
        "is_black": is_black,
    }


async def main():
    parser = argparse.ArgumentParser(description="MDRD GFR Equation Calculator")
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    patient_data = await get_patient_data(patient_id)

    demographics = patient_data.get("demographics", [])
    if not demographics:
        print("ERROR: Could not retrieve patient demographics")
        sys.exit(1)

    demo = demographics[0]
    age = demo.get("patient_age")
    age_unit = demo.get("patient_age_unit", "years")
    gender = demo.get("gender", "")

    if age_unit != "years":
        print(f"WARNING: Age unit is {age_unit}, expected years")

    is_female = gender.lower() in ["female", "f"]

    creatinine_data = patient_data.get("creatinine_data", [])
    if not creatinine_data:
        print("ERROR: Could not retrieve serum creatinine")
        sys.exit(1)

    cr_values = []
    for cr_row in creatinine_data:
        try:
            cr_val = float(cr_row["test_result"])
        except (ValueError, TypeError):
            continue
        cr_values.append({
            "value": cr_val,
            "unit": cr_row.get("unit", "mg/dL"),
            "time": cr_row.get("report_time", "N/A"),
            "comment": cr_row.get("comment", ""),
        })

    if not cr_values:
        print("ERROR: No valid creatinine values found")
        sys.exit(1)

    current_cr = cr_values[-1]
    Scr_current = current_cr["value"]
    cr_unit = current_cr["unit"]
    current_time = current_cr["time"]

    race_data = patient_data.get("race_data", [])
    is_black = False
    if race_data:
        ethnicity = race_data[0].get("ethnicity", "")
        if ethnicity:
            eth_lower = ethnicity.lower().strip()
            if eth_lower in ["black", "african american", "african-american"] or \
               (eth_lower.startswith("black") and not eth_lower.startswith("non-black")):
                is_black = True

    outpatient_baseline_cr = None
    admission_data = patient_data.get("admission_data", [])
    if admission_data and isinstance(admission_data, list) and len(admission_data) > 0:
        adm = admission_data[0]
        for field in ["present_illness", "accessory_examination", "document_content"]:
            text = adm.get(field, "")
            if text:
                extracted = extract_baseline_cr_from_text(text)
                if extracted:
                    outpatient_baseline_cr = extracted
                    break

    baseline_scr = None
    baseline_source = None
    if outpatient_baseline_cr is not None:
        baseline_scr = outpatient_baseline_cr
        baseline_source = "Outpatient baseline (from admission record)"
    elif len(cr_values) > 1:
        min_cr = min(cr_values, key=lambda x: x["value"])
        baseline_scr = min_cr["value"]
        baseline_source = "Lowest inpatient creatinine (proxy for baseline)"
    elif len(cr_values) == 1:
        baseline_scr = cr_values[0]["value"]
        baseline_source = "Only available creatinine"

    scr_rising = len(cr_values) > 1 and cr_values[-1]["value"] > cr_values[0]["value"]

    # ================================================================
    print("=" * 70)
    print("  MDRD GFR Equation (4-Variable)")
    print("=" * 70)
    print(f"  Patient ID:    {patient_id}")
    print(f"  Age:           {age} years")
    print(f"  Gender:        {'Female' if is_female else 'Male'}")
    print(f"  Race:          {'Black' if is_black else 'Non-Black'}")
    print()

    # ================================================================
    # SECTION 1: Baseline MDRD GFR (for CKD staging)
    # ================================================================
    results_baseline = None
    if baseline_scr is not None and (scr_rising or outpatient_baseline_cr is not None):
        results_baseline = calculate_mdrd_gfr(
            Scr=baseline_scr, age=age, is_female=is_female, is_black=is_black
        )

        print("=" * 70)
        print("  STABLE BASELINE MDRD GFR — For CKD Staging")
        print("=" * 70)
        print(f"  Baseline SCr Source: {baseline_source}")
        print(f"  Baseline SCr:        {baseline_scr} mg/dL")
        print("-" * 70)
        print(f"  MDRD GFR (baseline): {results_baseline['gfr']} mL/min/1.73m²")
        print(f"  CKD Stage:           {results_baseline['ckd_stage']}")
        print("=" * 70)
        print()
        print("  NOTE: This eGFR is calculated from the stable baseline creatinine")
        print("  and represents the patient's TRUE baseline kidney function for")
        print("  CKD staging. The admission/current creatinine values reflect AKI")
        print("  and should NOT be used for CKD staging.")
        print()

    # ================================================================
    # SECTION 2: Inpatient creatinine values (during AKI)
    # ================================================================
    print("-" * 70)
    print("  INPATIENT SERUM CREATININE AND MDRD eGFR RESULTS")
    print("-" * 70)
    if scr_rising:
        print("  WARNING: SCr is RISING — these eGFR values UNDERESTIMATE true GFR")
        print("  (MDRD assumes steady-state creatinine.)")
        print("  Use baseline MDRD GFR above for CKD staging, and keGFR")
        print("  or measured CrCl for current drug dosing.\n")

    inpatient_results = []
    for i, cr in enumerate(cr_values):
        scr = cr["value"]
        result = calculate_mdrd_gfr(Scr=scr, age=age, is_female=is_female, is_black=is_black)

        if i == 0 and len(cr_values) > 1:
            label = "ADMISSION"
        elif i == len(cr_values) - 1:
            label = "CURRENT"
        else:
            label = "INTERIM"

        result["label"] = label
        result["scr"] = scr
        result["time"] = cr["time"]
        inpatient_results.append(result)

        print(f"  [{label}] {cr['time']} | SCr: {scr} {cr['unit']}")
        print(f"    MDRD GFR: {result['gfr']} mL/min/1.73m² -> {result['ckd_stage']}")

    print()

    # ================================================================
    # SECTION 3: Clinical interpretation
    # ================================================================
    print("=" * 70)
    print("  CLINICAL INTERPRETATION")
    print("=" * 70)

    if results_baseline is not None:
        print(f"\n  > BASELINE KIDNEY FUNCTION (for CKD staging & prognosis):")
        print(f"    Stable baseline SCr:  ~{baseline_scr} mg/dL")
        print(f"    MDRD GFR:             {results_baseline['gfr']} mL/min/1.73m²")
        print(f"    CKD Stage:            {results_baseline['ckd_stage']}")
        print()

    current_result = inpatient_results[-1]
    print(f"  > CURRENT KIDNEY FUNCTION (affected by AKI):")
    print(f"    Current SCr:          {current_result['scr']} mg/dL")
    print(f"    MDRD GFR:             {current_result['gfr']} mL/min/1.73m² (UNRELIABLE)")
    print(f"    (non-steady-state SCr -> MDRD underestimates true GFR)")
    print()

    if results_baseline is not None and scr_rising:
        delta = current_result['scr'] - baseline_scr
        ratio = current_result['scr'] / baseline_scr
        print(f"  > AKI ASSESSMENT:")
        print(f"    SCr rose from ~{baseline_scr} to {current_result['scr']} mg/dL")
        print(f"    Ratio to baseline:    {ratio:.2f}x")
        print(f"    Absolute increase:    {delta:.2f} mg/dL")
        if ratio >= 3.0 or current_result['scr'] >= 4.0:
            aki_stage = "Stage 3 AKI"
        elif ratio >= 2.0:
            aki_stage = "Stage 2 AKI"
        elif ratio >= 1.5 or delta >= 0.3:
            aki_stage = "Stage 1 AKI"
        else:
            aki_stage = "No AKI by KDIGO criteria"
        print(f"    KDIGO Assessment:     {aki_stage}")
        print()

    print(f"  > KEY CLINICAL POINTS:")
    if results_baseline is not None:
        print(f"    1. CKD STAGING: Use MDRD GFR of {results_baseline['gfr']} mL/min/1.73m²")
        print(f"       ({results_baseline['ckd_stage']}) based on stable baseline SCr ~{baseline_scr} mg/dL.")
        print(f"    2. DRUG DOSING: During AKI, use keGFR or measured CrCl")
        print(f"       instead of static eGFR, as SCr is not at steady state.")
        print(f"    3. PROGNOSIS: AKI superimposed on CKD {results_baseline['ckd_stage']}.")
        print(f"       After AKI resolves, SCr may not fully return to ~{baseline_scr} mg/dL.")
    else:
        print(f"    1. No outpatient baseline found; CKD staging uses lowest")
        print(f"       inpatient SCr as proxy — may still reflect AKI.")
        print(f"    2. DRUG DOSING: During AKI, use keGFR or measured CrCl.")
    print()

    output = {
        "patient_id": patient_id,
        "age": age,
        "is_female": is_female,
        "is_black": is_black,
        "baseline_scr": baseline_scr,
        "baseline_source": baseline_source,
        "current_scr": current_result['scr'],
        "current_scr_time": str(current_result['time']),
        "mdrd_gfr_baseline": results_baseline['gfr'] if results_baseline else None,
        "ckd_stage_baseline": results_baseline['ckd_stage'] if results_baseline else None,
        "mdrd_gfr_current": current_result['gfr'],
        "ckd_stage_current": current_result['ckd_stage'],
    }
    print(f"\nJSON_OUTPUT: {json.dumps(output, indent=2)}")


if __name__ == "__main__":
    asyncio.run(main())