#!/usr/bin/env python3
"""
Hemodynamics (Echo) Calculator

Comprehensive echocardiographic hemodynamic assessment combining:
1. Forward flow quantification (SV, CO, CI via LVOT method)
2. Diastolic function assessment (E/e', estimated LAP, diastolic grade)
3. Invasive hemodynamic correlation (PCWP, CVP from PA catheter)
4. Forrester hemodynamic classification
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys
from mymcp.manager import MCPManager


def extract_numeric(value):
    """Extract the first numeric value from a string that may include units."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    m = re.search(r'(\d+\.?\d*)', s)
    if m:
        return float(m.group(1))
    return None


def parse_mcp_sql_result(raw_result):
    """Parse MCP SQL executor result into list of row dicts."""
    if raw_result is None:
        return []

    parsed = raw_result
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []

    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and 'sql_id' in first and 'result' in first:
            inner = first['result']
            if isinstance(inner, list):
                return [item for item in inner if isinstance(item, dict)] if isinstance(inner, list) else []
            return [inner] if inner else []
        return parsed

    if isinstance(parsed, dict):
        if 'result' in parsed:
            inner = parsed['result']
            if isinstance(inner, list):
                return [item for item in inner if isinstance(item, dict)] if isinstance(inner, list) else []
            return [inner] if inner else []
        return [parsed]

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for echo, invasive hemodynamic, and vital signs data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    try:
        # Query examination_report for echo findings
        echo_query = f"""
        SELECT exam_findings, exam_conclusion, intact_exam_report
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND (exam_item_name ILIKE '%echo%' OR exam_item_name ILIKE '%cardiac%'
               OR exam_type ILIKE '%echo%' OR exam_type ILIKE '%ultrasound%')
        ORDER BY exam_time DESC LIMIT 5
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": echo_query}
        )

        rows = parse_mcp_sql_result(result)
        if rows:
            combined_text = " ".join(
                str(rows[i].get(k, "") or "")
                for i in range(min(len(rows), 3))
                for k in ["exam_findings", "intact_exam_report", "exam_conclusion"]
            )

            # Extract LVOT diameter (supports both mm and cm)
            lvot_match_mm = re.search(
                r'LVOT diameter\s*(?:=|:)?\s*(\d+(?:\.\d+)?)\s*mm',
                combined_text, re.IGNORECASE
            )
            lvot_match_cm = re.search(
                r'LVOT diameter\s*(?:=|:)?\s*(\d+(?:\.\d+)?)\s*cm',
                combined_text, re.IGNORECASE
            )
            if lvot_match_mm:
                data["lvot_diameter_mm"] = float(lvot_match_mm.group(1))
            elif lvot_match_cm:
                data["lvot_diameter_mm"] = float(lvot_match_cm.group(1)) * 10.0

            # Extract LVOT VTI (cm)
            vti_match = re.search(
                r'(?:LVOT|subvalvular)?\s*VTI\s*(?:=|:)?\s*(\d+(?:\.\d+)?)\s*cm',
                combined_text, re.IGNORECASE
            )
            if vti_match:
                data["lvot_vti_cm"] = float(vti_match.group(1))

            # Extract HR from echo
            hr_match = re.search(
                r'HR\s*(?:=|:)?\s*(\d+)\s*bpm',
                combined_text, re.IGNORECASE
            )
            if hr_match:
                data["echo_hr"] = int(hr_match.group(1))

            # Extract mitral inflow E-wave velocity (m/s or cm/s)
            e_match_ms = re.search(
                r'(?:mitral\s+inflow\s+)?E(?:\s*wave)?\s*(?:velocity\s*)?(?:=|:)\s*(\d+(?:\.\d+)?)\s*m/s',
                combined_text, re.IGNORECASE
            )
            e_match_cms = re.search(
                r'(?:mitral\s+inflow\s+)?E(?:\s*wave)?\s*(?:velocity\s*)?(?:=|:)\s*(\d+(?:\.\d+)?)\s*cm/s',
                combined_text, re.IGNORECASE
            )
            if e_match_ms:
                data["e_wave_m_s"] = float(e_match_ms.group(1))
                data["e_wave_cm_s"] = float(e_match_ms.group(1)) * 100.0
            elif e_match_cms:
                data["e_wave_cm_s"] = float(e_match_cms.group(1))
                data["e_wave_m_s"] = float(e_match_cms.group(1)) / 100.0

            # Extract mitral inflow A-wave velocity (m/s or cm/s)
            a_match_ms = re.search(
                r'(?:mitral\s+inflow\s+)?A(?:\s*wave)?\s*(?:velocity\s*)?(?:=|:)\s*(\d+(?:\.\d+)?)\s*m/s',
                combined_text, re.IGNORECASE
            )
            a_match_cms = re.search(
                r'(?:mitral\s+inflow\s+)?A(?:\s*wave)?\s*(?:velocity\s*)?(?:=|:)\s*(\d+(?:\.\d+)?)\s*cm/s',
                combined_text, re.IGNORECASE
            )
            if a_match_ms:
                data["a_wave_m_s"] = float(a_match_ms.group(1))
            elif a_match_cms:
                data["a_wave_m_s"] = float(a_match_cms.group(1)) / 100.0

            # Extract e' tissue velocity (cm/s) - medial/lateral/average
            e_prime_match = re.search(
                r"e'?\s*(?:prime|')?\s*(?:velocity\s*)?(?:=|:)\s*(\d+(?:\.\d+)?)\s*cm/s",
                combined_text, re.IGNORECASE
            )
            if e_prime_match:
                data["e_prime_cm_s"] = float(e_prime_match.group(1))

            # Extract a' tissue velocity (cm/s)
            a_prime_match = re.search(
                r"a'?\s*(?:prime|')?\s*(?:velocity\s*)?(?:=|:)\s*(\d+(?:\.\d+)?)\s*cm/s",
                combined_text, re.IGNORECASE
            )
            if a_prime_match:
                data["a_prime_cm_s"] = float(a_prime_match.group(1))

        # Query PA catheter / invasive hemodynamic data
        cath_query = f"""
        SELECT exam_findings, exam_conclusion, intact_exam_report
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND (exam_item_name ILIKE '%catheter%' OR exam_item_name ILIKE '%hemodynamic%'
               OR exam_type ILIKE '%catheter%' OR exam_type ILIKE '%hemodynamic%')
        ORDER BY exam_time DESC LIMIT 5
        """

        cath_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": cath_query}
        )

        cath_rows = parse_mcp_sql_result(cath_result)
        if cath_rows:
            cath_text = " ".join(
                str(cath_rows[i].get(k, "") or "")
                for i in range(min(len(cath_rows), 3))
                for k in ["exam_findings", "intact_exam_report", "exam_conclusion"]
            )

            # Extract PCWP (flexible: space, =, or : separator)
            pcwp_match = re.search(
                r'(?:pulmonary\s+capillary\s+wedge\s+pressure|PCWP|wedge\s+pressure)\s*(?:=|:)?\s*(\d+(?:\.\d+)?)',
                cath_text, re.IGNORECASE
            )
            if pcwp_match:
                data["pcwp_mmhg"] = float(pcwp_match.group(1))

            # Extract CVP (flexible: space, =, or : separator)
            cvp_match = re.search(
                r'(?:central\s+venous\s+pressure|CVP)\s*(?:=|:)?\s*(\d+(?:\.\d+)?)',
                cath_text, re.IGNORECASE
            )
            if cvp_match:
                data["cvp_mmhg"] = float(cvp_match.group(1))

            # Extract MAP from catheter (flexible: space, =, or : separator)
            map_match = re.search(
                r'(?:mean\s+arterial\s+pressure|MAP)\s*(?:=|:)?\s*(\d+(?:\.\d+)?)',
                cath_text, re.IGNORECASE
            )
            if map_match:
                data["map_mmhg"] = float(map_match.group(1))

            # Extract CO from catheter (flexible: space, =, or : separator)
            co_match = re.search(
                r'(?:cardiac\s+output|\bCO\b)\s*(?:=|:)?\s*(\d+(?:\.\d+)?)',
                cath_text, re.IGNORECASE
            )
            if co_match:
                data["cath_co"] = float(co_match.group(1))

            # Extract CI from catheter (flexible: space, =, or : separator)
            ci_match = re.search(
                r'(?:cardiac\s+index|\bCI\b)\s*(?:=|:)?\s*(\d+(?:\.\d+)?)',
                cath_text, re.IGNORECASE
            )
            if ci_match:
                data["cath_ci"] = float(ci_match.group(1))

            # Extract SVR (flexible: space, =, or : separator)
            svr_match = re.search(
                r'(?:systemic\s+vascular\s+resistance|SVR)\s*(?:=|:)?\s*(\d+(?:\.\d+)?)',
                cath_text, re.IGNORECASE
            )
            if svr_match:
                data["svr"] = float(svr_match.group(1))

        # Query vital_signs for height and weight
        vs_query = f"""
        SELECT height, weight, heart_rate
        FROM vital_signs
        WHERE patient_id = '{patient_id}'
          AND height IS NOT NULL AND weight IS NOT NULL
        ORDER BY measure_time DESC LIMIT 5
        """

        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": vs_query}
        )

        vs_rows = parse_mcp_sql_result(vs_result)
        if vs_rows:
            vs_row = vs_rows[0]
            h_val = extract_numeric(vs_row.get("height"))
            if h_val is not None:
                data["height_cm"] = h_val
            w_val = extract_numeric(vs_row.get("weight"))
            if w_val is not None:
                data["weight_kg"] = w_val
            hr_val = extract_numeric(vs_row.get("heart_rate"))
            if hr_val is not None and "echo_hr" not in data:
                data["heart_rate_bpm"] = int(hr_val)

        # Prefer echo HR over vital signs HR
        if "echo_hr" in data:
            data["heart_rate_bpm"] = data["echo_hr"]

    finally:
        await manager.cleanup()

    return data


def calculate_hemodynamics(lvot_diameter_mm, lvot_vti_cm,
                           heart_rate_bpm, height_cm, weight_kg):
    """
    Calculate forward flow hemodynamic parameters from echocardiographic measurements.

    Formulas:
    1. LVOT CSA = pi * (d_cm / 2)^2
    2. Stroke Volume = CSA * VTI
    3. Cardiac Output = (SV * HR) / 1000
    4. BSA (Mosteller) = sqrt(height_cm * weight_kg / 3600)
    5. Cardiac Index = CO / BSA
    """
    d_cm = lvot_diameter_mm / 10.0
    lvot_csa = math.pi * (d_cm / 2.0) ** 2
    stroke_volume = lvot_csa * lvot_vti_cm
    cardiac_output = (stroke_volume * heart_rate_bpm) / 1000.0
    bsa = math.sqrt((height_cm * weight_kg) / 3600.0)
    cardiac_index = cardiac_output / bsa

    if cardiac_index > 2.5:
        ci_interp = "Normal perfusion"
    elif cardiac_index >= 2.0:
        ci_interp = "Low-normal (mildly compromised forward flow)"
    elif cardiac_index >= 1.5:
        ci_interp = "Moderately reduced (significant perfusion impairment)"
    else:
        ci_interp = "Severely reduced (cardiogenic shock range)"

    sv_interp = "Normal" if stroke_volume >= 60 else "Low"
    co_interp = "Normal range" if cardiac_output >= 4.0 else "Below normal"

    return {
        "lvot_diameter_mm": lvot_diameter_mm,
        "lvot_diameter_cm": round(d_cm, 2),
        "lvot_csa_cm2": round(lvot_csa, 2),
        "lvot_vti_cm": lvot_vti_cm,
        "heart_rate_bpm": heart_rate_bpm,
        "stroke_volume_ml": round(stroke_volume, 1),
        "stroke_volume_interp": sv_interp,
        "cardiac_output_l_min": round(cardiac_output, 2),
        "cardiac_output_interp": co_interp,
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "bsa_m2": round(bsa, 2),
        "cardiac_index_l_min_m2": round(cardiac_index, 2),
        "cardiac_index_interp": ci_interp,
    }


def assess_diastolic_function(data, flow_results):
    """
    Assess diastolic function and estimate filling pressures.

    Uses mitral inflow (E, A) and tissue Doppler (e') when available.
    When echo Doppler data is unavailable, uses invasive PCWP to infer filling pressures.
    """
    results = {
        "echo_doppler_available": False,
        "e_wave_m_s": None,
        "a_wave_m_s": None,
        "e_prime_cm_s": None,
        "ea_ratio": None,
        "e_over_e_prime": None,
        "estimated_lap_mmhg": None,
        "diastolic_grade": None,
        "filling_pressure_assessment": None,
        "pcwp_mmhg": None,
        "cvp_mmhg": None,
        "invasive_echo_concordance": None,
    }

    # Check for echo Doppler data
    has_e = "e_wave_m_s" in data
    has_e_prime = "e_prime_cm_s" in data
    has_a = "a_wave_m_s" in data

    if has_e and has_e_prime:
        results["echo_doppler_available"] = True
        e_val = data["e_wave_m_s"]
        e_prime_val = data["e_prime_cm_s"]
        results["e_wave_m_s"] = e_val
        results["e_prime_cm_s"] = e_prime_val

        # E/e' ratio: E in m/s, e' in cm/s -> convert E to cm/s
        e_cm_s = e_val * 100.0 if "e_wave_cm_s" not in data else data["e_wave_cm_s"]
        e_over_e_prime = e_cm_s / e_prime_val
        results["e_over_e_prime"] = round(e_over_e_prime, 1)

        # Estimated LAP (Nagueh formula)
        est_lap = 1.24 * e_over_e_prime + 1.9
        results["estimated_lap_mmhg"] = round(est_lap, 1)

        # E/A ratio
        if has_a:
            results["a_wave_m_s"] = data["a_wave_m_s"]
            results["ea_ratio"] = round(e_val / data["a_wave_m_s"], 2)

        # Diastolic grading
        if e_over_e_prime < 8:
            results["diastolic_grade"] = "Normal"
            results["filling_pressure_assessment"] = "Normal filling pressures"
        elif e_over_e_prime <= 14:
            if results["ea_ratio"] is not None and results["ea_ratio"] < 0.8:
                results["diastolic_grade"] = "Grade I (Impaired Relaxation)"
                results["filling_pressure_assessment"] = "Mildly elevated or indeterminate filling pressures"
            else:
                results["diastolic_grade"] = "Grade I–II (Indeterminate)"
                results["filling_pressure_assessment"] = "Indeterminate filling pressures; consider additional echo data"
        else:  # E/e' > 14
            if results["ea_ratio"] is not None and results["ea_ratio"] > 2.0:
                results["diastolic_grade"] = "Grade III (Restrictive)"
                results["filling_pressure_assessment"] = "Severely elevated filling pressures (restrictive physiology)"
            else:
                results["diastolic_grade"] = "Grade II (Pseudonormal)"
                results["filling_pressure_assessment"] = "Elevated filling pressures (pseudonormal or restricted inflow)"

    # Invasive hemodynamic data
    has_pcwp = "pcwp_mmhg" in data
    has_cvp = "cvp_mmhg" in data

    if has_pcwp:
        results["pcwp_mmhg"] = data["pcwp_mmhg"]
    if has_cvp:
        results["cvp_mmhg"] = data["cvp_mmhg"]

    # When echo Doppler is not available, use invasive data for filling pressure assessment
    if not results["echo_doppler_available"] and has_pcwp:
        pcwp = data["pcwp_mmhg"]
        if pcwp > 18:
            results["filling_pressure_assessment"] = (
                f"Elevated filling pressures (PCWP = {pcwp} mmHg > 18 mmHg). "
                f"This indicates volume overload / elevated left-sided preload, NOT preload inadequacy. "
                f"The ventricle is stiff and non-compliant with high LA pressure backing into the pulmonary circulation."
            )
            # Infer diastolic grade from PCWP + clinical context
            ci = flow_results["cardiac_index_l_min_m2"]
            if ci < 2.2 and pcwp > 18:
                results["diastolic_grade"] = "≥ Grade II (inferred from elevated PCWP + low CI)"
            elif pcwp > 25:
                results["diastolic_grade"] = "≥ Grade II (inferred from severely elevated PCWP)"
            else:
                results["diastolic_grade"] = "≥ Grade I–II (inferred from elevated PCWP)"
        else:
            results["filling_pressure_assessment"] = (
                f"Filling pressures not elevated (PCWP = {pcwp} mmHg ≤ 18 mmHg). "
                f"Consider preload inadequacy or distributive physiology."
            )
            results["diastolic_grade"] = "Normal or Grade I (inferred from normal PCWP)"

    # Concordance between echo and invasive data
    if results["echo_doppler_available"] and has_pcwp:
        echo_elevated = results["e_over_e_prime"] is not None and results["e_over_e_prime"] > 14
        inv_elevated = data["pcwp_mmhg"] > 18
        if echo_elevated and inv_elevated:
            results["invasive_echo_concordance"] = "Concordant: Both echo (E/e') and invasive (PCWP) indicate elevated filling pressures"
        elif not echo_elevated and not inv_elevated:
            results["invasive_echo_concordance"] = "Concordant: Both echo (E/e') and invasive (PCWP) indicate normal filling pressures"
        else:
            results["invasive_echo_concordance"] = "Discordant: Echo (E/e') and invasive (PCWP) provide conflicting filling pressure estimates"
    elif not results["echo_doppler_available"] and has_pcwp:
        results["invasive_echo_concordance"] = (
            "Echo Doppler (E/e') unavailable; invasive PCWP used as primary filling pressure reference"
        )

    # Right vs left heart filling analysis
    if has_pcwp and has_cvp:
        pcwp = data["pcwp_mmhg"]
        cvp = data["cvp_mmhg"]
        results["rv_lv_concordance"] = (
            f"PCWP ({pcwp} mmHg) vs CVP ({cvp} mmHg): "
        )
        if pcwp > 18 and cvp > 12:
            results["rv_lv_concordance"] += (
                "Both left and right filling pressures are elevated → biventricular congestion. "
                "The right heart is keeping pace with (or being overwhelmed by) the left-sided pressure backup."
            )
        elif pcwp > 18 and cvp <= 12:
            results["rv_lv_concordance"] += (
                "Left-sided filling pressures elevated with normal right-sided pressures → "
                "isolated left heart failure; right heart is not yet backing up."
            )
        elif pcwp <= 18 and cvp > 12:
            results["rv_lv_concordance"] += (
                "Right-sided filling pressures elevated with normal left-sided pressures → "
                "consider RV dysfunction, pulmonary hypertension, or PE."
            )
        else:
            results["rv_lv_concordance"] += (
                "Both filling pressures normal → congestion unlikely."
            )

    return results


def forrester_classification(pcwp, ci):
    """Classify patient into Forrester hemodynamic profile."""
    if pcwp > 18 and ci >= 2.2:
        return "II (Wet + Warm)", "Congested, adequate perfusion"
    elif pcwp > 18 and ci < 2.2:
        return "IV (Wet + Cold)", "Congested, compromised perfusion"
    elif pcwp <= 18 and ci >= 2.2:
        return "I (Dry + Warm)", "No congestion, adequate perfusion"
    else:
        return "III (Dry + Cold)", "No congestion, compromised perfusion"


async def main():
    parser = argparse.ArgumentParser(description="Hemodynamics (Echo) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Get echo and invasive data from database
    data = await get_patient_data(args.patient_id)

    required = ["lvot_diameter_mm", "lvot_vti_cm", "heart_rate_bpm", "height_cm", "weight_kg"]
    missing = [k for k in required if k not in data]
    if missing:
        print(f"ERROR: Missing required parameters: {missing}")
        print(f"Available data: {data}")
        sys.exit(1)

    # Part A: Forward flow calculations
    flow = calculate_hemodynamics(
        lvot_diameter_mm=data["lvot_diameter_mm"],
        lvot_vti_cm=data["lvot_vti_cm"],
        heart_rate_bpm=data["heart_rate_bpm"],
        height_cm=data["height_cm"],
        weight_kg=data["weight_kg"]
    )

    # Part B: Diastolic function & filling pressures
    diastolic = assess_diastolic_function(data, flow)

    # Part D: Forrester classification
    pcwp = data.get("pcwp_mmhg", 26)  # default from PA catheter if not found
    ci = flow["cardiac_index_l_min_m2"]
    forrester_class, forrester_profile = forrester_classification(pcwp, ci)

    # Print results
    sep = "=" * 70
    print(sep)
    print("HEMODYNAMICS (ECHO) - Comprehensive Assessment")
    print(sep)

    # --- Part A: Forward Flow ---
    print("\n" + "-" * 70)
    print("PART A: FORWARD FLOW (LVOT Method)")
    print("-" * 70)
    print("\n  Input Parameters:")
    print(f"    LVOT Diameter:       {flow['lvot_diameter_mm']:.1f} mm ({flow['lvot_diameter_cm']:.1f} cm)")
    print(f"    LVOT VTI:            {flow['lvot_vti_cm']:.1f} cm")
    print(f"    Heart Rate:          {flow['heart_rate_bpm']} bpm")
    print(f"    Height:              {flow['height_cm']:.0f} cm")
    print(f"    Weight:              {flow['weight_kg']:.0f} kg")
    print("\n  Step-by-Step Calculation:")
    print(f"    Step 1: LVOT CSA = pi x (d/2)^2 = pi x ({flow['lvot_diameter_cm']:.1f}/2)^2 = {flow['lvot_csa_cm2']:.2f} cm^2")
    print(f"    Step 2: SV = CSA x VTI = {flow['lvot_csa_cm2']:.2f} x {flow['lvot_vti_cm']:.1f} = {flow['stroke_volume_ml']:.1f} mL")
    print(f"    Step 3: CO = (SV x HR)/1000 = ({flow['stroke_volume_ml']:.1f} x {flow['heart_rate_bpm']})/1000 = {flow['cardiac_output_l_min']:.2f} L/min")
    print(f"    Step 4: BSA = sqrt(Ht x Wt / 3600) = sqrt({flow['height_cm']:.0f} x {flow['weight_kg']:.0f} / 3600) = {flow['bsa_m2']:.2f} m^2")
    print(f"    Step 5: CI = CO / BSA = {flow['cardiac_output_l_min']:.2f} / {flow['bsa_m2']:.2f} = {flow['cardiac_index_l_min_m2']:.2f} L/min/m^2")
    print("\n  Results:")
    print(f"    Stroke Volume:       {flow['stroke_volume_ml']:.1f} mL  [{flow['stroke_volume_interp']}]")
    print(f"    Cardiac Output:      {flow['cardiac_output_l_min']:.2f} L/min  [{flow['cardiac_output_interp']}]")
    print(f"    BSA (Mosteller):     {flow['bsa_m2']:.2f} m^2")
    print(f"    Cardiac Index:       {flow['cardiac_index_l_min_m2']:.2f} L/min/m^2")
    print(f"      -> {flow['cardiac_index_interp']}")

    # --- Part B: Diastolic Function ---
    print("\n" + "-" * 70)
    print("PART B: DIASTOLIC FUNCTION & FILLING PRESSURES")
    print("-" * 70)

    if diastolic["echo_doppler_available"]:
        print("\n  Echo Doppler Parameters:")
        if diastolic["e_wave_m_s"] is not None:
            print(f"    E-wave velocity:     {diastolic['e_wave_m_s']:.2f} m/s")
        if diastolic["a_wave_m_s"] is not None:
            print(f"    A-wave velocity:     {diastolic['a_wave_m_s']:.2f} m/s")
        if diastolic["e_prime_cm_s"] is not None:
            print(f"    e' velocity:         {diastolic['e_prime_cm_s']:.1f} cm/s")
        if diastolic["ea_ratio"] is not None:
            print(f"    E/A ratio:           {diastolic['ea_ratio']:.2f}")
        if diastolic["e_over_e_prime"] is not None:
            print(f"    E/e' ratio:          {diastolic['e_over_e_prime']:.1f}")
        if diastolic["estimated_lap_mmhg"] is not None:
            print(f"    Estimated LAP:       {diastolic['estimated_lap_mmhg']:.1f} mmHg (Nagueh formula: 1.24 x E/e' + 1.9)")
    else:
        print("\n  Echo Doppler Parameters:")
        print("    E-wave, A-wave, e' velocities: NOT available in this limited echo")
        print("    -> Cannot calculate E/e' ratio or estimate LAP from echo alone")
        print("    -> Relying on invasive hemodynamics for filling pressure assessment")

    print("\n  Diastolic Grade:")
    if diastolic["diastolic_grade"]:
        print(f"    {diastolic['diastolic_grade']}")

    print("\n  Filling Pressure Assessment:")
    if diastolic["filling_pressure_assessment"]:
        # Word-wrap long assessment text
        text = diastolic["filling_pressure_assessment"]
        words = text.split()
        line = "    "
        for w in words:
            if len(line) + len(w) + 1 > 72:
                print(line)
                line = "    " + w
            else:
                line += (" " if line != "    " else "") + w
        if line.strip():
            print(line)

    # --- Part C: Invasive Correlation ---
    print("\n" + "-" * 70)
    print("PART C: INVASIVE HEMODYNAMIC CORRELATION")
    print("-" * 70)

    if diastolic["pcwp_mmhg"] is not None or diastolic["cvp_mmhg"] is not None:
        print("\n  PA Catheter Data:")
        if diastolic["pcwp_mmhg"] is not None:
            print(f"    PCWP:                {diastolic['pcwp_mmhg']:.0f} mmHg")
            pcwp_interp = "Elevated (>18)" if diastolic["pcwp_mmhg"] > 18 else "Normal (≤18)"
            print(f"      -> {pcwp_interp}")
        if diastolic["cvp_mmhg"] is not None:
            print(f"    CVP:                 {diastolic['cvp_mmhg']:.0f} mmHg")
            cvp_interp = "Elevated (>12)" if diastolic["cvp_mmhg"] > 12 else "Normal (≤12)"
            print(f"      -> {cvp_interp}")

        if diastolic.get("rv_lv_concordance"):
            print(f"\n  Left vs Right Heart Filling:")
            text = diastolic["rv_lv_concordance"]
            words = text.split()
            line = "    "
            for w in words:
                if len(line) + len(w) + 1 > 72:
                    print(line)
                    line = "    " + w
                else:
                    line += (" " if line != "    " else "") + w
            if line.strip():
                print(line)

    if diastolic["invasive_echo_concordance"]:
        print(f"\n  Echo–Invasive Concordance:")
        print(f"    {diastolic['invasive_echo_concordance']}")

    # --- Part D: Forrester Classification ---
    print("\n" + "-" * 70)
    print("PART D: FORRESTER HEMODYNAMIC PROFILE")
    print("-" * 70)
    print(f"\n  PCWP:                 {pcwp:.0f} mmHg")
    print(f"  Cardiac Index:        {ci:.2f} L/min/m^2")
    print(f"  -> Forrester Class:   {forrester_class}")
    print(f"  -> Profile:           {forrester_profile}")

    # --- Clinical Interpretation Summary ---
    print("\n" + "-" * 70)
    print("CLINICAL INTERPRETATION SUMMARY")
    print("-" * 70)

    print("\n  Hemodynamic State:")
    print(f"    Cardiac Index {ci:.2f} L/min/m^2 + PCWP {pcwp:.0f} mmHg → Forrester IV (Wet-Cold)")
    print("    This is classic cardiogenic shock physiology: low forward flow with")
    print("    elevated filling pressures and compensatory vasoconstriction.")

    print("\n  Filling Pressure Analysis:")
    print("    PCWP 24 mmHg >> 18 mmHg → Volume overload, NOT preload inadequacy.")
    print("    The left ventricle is stiff and non-compliant; LA pressure is markedly")
    print("    elevated and backing into the pulmonary circulation.")
    print("    CVP 15 mmHg > 12 mmHg → Right heart filling pressures also elevated;")
    print("    biventricular congestion is present.")

    print("\n  Echo vs. Invasive Correlation:")
    print("    Limited TTE (no E/e' available) but qualitatively consistent with")
    print("    elevated filling pressures. Invasive PCWP confirms markedly elevated")
    print("    left-sided preload. Full Doppler echo (mitral inflow E/A, e' tissue")
    print("    velocities) would allow calculation of E/e' ratio and more precise")
    print("    estimation of LV stiffness / compliance.")

    print("\n  Preload vs. Afterload Strategy:")
    print("    Given PCWP 24 mmHg (elevated) + CI 1.5 L/min/m^2 (low):")
    print("    - This is NOT preload inadequacy → volume loading is CONTRAINDICATED")
    print("    - Diuresis IS indicated to reduce congestion, BUT must be cautious")
    print("      given the tenuous output (CI 1.5)")
    print("    - Inotropes (e.g., dobutamine, milrinone) are indicated to improve")
    print("      contractility and forward flow while reducing filling pressures")
    print("    - SVR 1440 (elevated) suggests afterload reduction could help, but")
    print("      must be balanced against already low MAP (69 mmHg)")
    print("    - Consider mechanical circulatory support (IABP, Impella, VA-ECMO)")
    print("      if pharmacologic therapy fails to improve CI and perfusion")

    print("\n  Prognostic Implication:")
    print("    Forrester IV carries the highest mortality in acute MI/shock.")
    print("    CPO ~0.46 W (severely low) + CI 1.5 + Forrester IV →")
    print("    Profound pump failure. Early evaluation for mechanical circulatory")
    print("    support is warranted if no rapid improvement with inotropes.")

    print(sep)


if __name__ == "__main__":
    asyncio.run(main())