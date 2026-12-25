#!/usr/bin/env python3
"""
Cardiac Power Output (CPO) Calculator

Calculates CPO using MAP and Cardiac Output.
CPO = (MAP × CO) / 451  [Watts]

Supports two modes:
1. Echo-based: Parses LVOT/MV data from echocardiography reports to compute
   CO, then calculates CPO. Also computes forward CPO in valvular regurgitation.
2. Fick-based: Uses hemoglobin, SaO2, SvO2 to compute CO via Fick method.

Inputs from EHR:
  - vital_signs: systolic_pressure, diastolic_pressure, heart_rate, height, weight
  - examination_report: echo findings with LVOT diameter, LVOT VTI, MV annulus, MV VTI
  - laboratory_result: Hemoglobin (g/dL) [for Fick method]

Clinician-supplied defaults (for Fick method):
  - SaO2 = 94% (arterial oxygen saturation)
  - SvO2 = 48% (mixed venous oxygen saturation)
"""

import argparse
import asyncio
import os
import sys
import json
import re
import math

from mymcp.manager import MCPManager


def parse_numeric(value) -> float:
    """Extract numeric value from a string that may include units (e.g., '82 mmHg', '124 bpm')."""
    if value is None:
        raise ValueError("Cannot parse None as numeric value")
    if isinstance(value, (int, float)):
        return float(value)
    m = re.search(r'[-+]?[\d.]+', str(value))
    if m:
        return float(m.group(0))
    raise ValueError(f"Cannot extract numeric value from '{value}'")


def parse_numeric_or_none(value) -> float:
    """Like parse_numeric but returns None instead of raising on missing data."""
    if value is None:
        return None
    try:
        return parse_numeric(value)
    except (ValueError, TypeError):
        return None


def parse_estimated_co(findings_text: str) -> float:
    """Parse estimated cardiac output from echo findings text (e.g., 'Estimated cardiac output ~2.0 L/min')."""
    if not findings_text:
        return None
    # Match patterns like 'Estimated cardiac output ~2.0 L/min' or 'cardiac output approximately 2.0 L/min'
    m = re.search(r'(?:estimated\s+)?cardiac\s+output\s*[~≈]?' +
                  r'(?:approximately\s*)?([\d.]+)\s*L/min', findings_text, re.IGNORECASE)
    if m:
        return float(m.group(1))
    # Also try 'CO ~2.0 L/min'
    m = re.search(r'\bCO\s*[~≈]?(?:approximately\s*)?([\d.]+)\s*L/min', findings_text, re.IGNORECASE)
    if m:
        return float(m.group(1))
    return None


def parse_echo_findings(findings_text: str) -> dict:
    """Parse LVOT, MV, LV dimension, and regurgitant measurements from echo findings text."""
    data = {}
    # LVOT diameter (supports mm and cm units, colon/semicolon formatting)
    m = re.search(r'LVOT[:\s]+diameter\s+([\d.]+)\s*(mm|cm)', findings_text, re.IGNORECASE)
    if m:
        val = float(m.group(1))
        unit = m.group(2).lower()
        data['lvot_diameter'] = val / 10.0 if unit == 'mm' else val
    # LVOT VTI (supports various prefixes like 'LVOT: ... VTI' or 'LVOT VTI')
    m = re.search(r'(?:LVOT[:\s;]*.*?|LVOT\s+)VTI\s+([\d.]+)\s*cm', findings_text, re.IGNORECASE)
    if m:
        data['lvot_vti'] = float(m.group(1))
    # Mitral inflow annulus diameter
    m = re.search(r'(?:Mitral|MV)\s+(?:inflow[:\s]*)?annulus\s+diameter\s+([\d.]+)\s*cm', findings_text, re.IGNORECASE)
    if m:
        data['mv_annulus'] = float(m.group(1))
    # Mitral VTI - match 'Mitral inflow...VTI', 'Mitral VTI', or 'MV VTI'
    m = re.search(r'(?:Mitral\s+inflow[\s\S]*?|Mitral\s+|MV\s+)VTI\s+([\d.]+)\s*cm', findings_text, re.IGNORECASE)
    if m:
        data['mv_vti'] = float(m.group(1))
    # Peak regurgitant velocity
    m = re.search(r'(?:peak|maximum)\s+regurgitant\s+velocity\s+([\d.]+)\s*m/s', findings_text, re.IGNORECASE)
    if m:
        data['peak_regurg_velocity'] = float(m.group(1))
    # PISA radius
    m = re.search(r'(?:flow\s+convergence|PISA)\s+radius\s+([\d.]+)\s*cm', findings_text, re.IGNORECASE)
    if m:
        data['pisa_radius'] = float(m.group(1))
    # Aliasing velocity
    m = re.search(r'aliasing\s+velocity\s+([\d.]+)\s*cm/s', findings_text, re.IGNORECASE)
    if m:
        data['aliasing_velocity'] = float(m.group(1))
    # LVEDD (Left Ventricular End-Diastolic Dimension)
    m = re.search(r'LVEDD\s+([\d.]+)\s*(mm|cm)', findings_text, re.IGNORECASE)
    if m:
        val = float(m.group(1))
        unit = m.group(2).lower()
        data['lvedd'] = val / 10.0 if unit == 'mm' else val  # store in cm
    # LVESD (Left Ventricular End-Systolic Dimension)
    m = re.search(r'LVESD\s+([\d.]+)\s*(mm|cm)', findings_text, re.IGNORECASE)
    if m:
        val = float(m.group(1))
        unit = m.group(2).lower()
        data['lvesd'] = val / 10.0 if unit == 'mm' else val  # store in cm
    # Regurgitant volume
    m = re.search(r'regurgitant\s+volume\s+(?:approximately\s+)?([\d.]+)\s*mL', findings_text, re.IGNORECASE)
    if m:
        data['regurgitant_volume'] = float(m.group(1))
    # Regurgitant fraction
    m = re.search(r'regurgitant\s+fraction\s+(?:approximately\s+)?([\d.]+)\s*%', findings_text, re.IGNORECASE)
    if m:
        data['regurgitant_fraction'] = float(m.group(1))
    # EROA
    m = re.search(r'(?:effective\s+regurgitant\s+orifice\s+area|EROA)\s+(?:approximately\s+)?([\d.]+)\s*cm', findings_text, re.IGNORECASE)
    if m:
        data['eroa'] = float(m.group(1))
    return data


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch vital signs, echo data, and hemoglobin from EHR database."""

    # Query vital signs
    vs_query = f"""
    SELECT systolic_pressure, diastolic_pressure, heart_rate, height, weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC NULLS LAST
    LIMIT 1
    """

    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )

    vs_data = json.loads(vs_result)
    if not vs_data or not vs_data[0].get("result"):
        raise ValueError(f"No vital signs found for patient {patient_id}")

    vs_rows = vs_data[0]["result"]
    vs = vs_rows[0] if isinstance(vs_rows, list) else vs_rows

    # Query echo report
    echo_query = f"""
    SELECT exam_findings
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
      AND (exam_type = 'Echocardiography'
           OR exam_type ILIKE '%echocardiography%'
           OR exam_type ILIKE '%echo%'
           OR exam_type ILIKE '%ultrasound%'
           OR exam_type ILIKE '%cardiolog%')
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1
    """

    echo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": echo_query}
    )

    echo_data = json.loads(echo_result)
    echo_findings = None
    echo_parsed = {}
    if echo_data and echo_data[0].get("result"):
        echo_rows = echo_data[0]["result"]
        if isinstance(echo_rows, list) and len(echo_rows) > 0:
            echo_findings = echo_rows[0].get("exam_findings", "")
            if echo_findings:
                echo_parsed = parse_echo_findings(echo_findings)

    # Query hemoglobin (optional, for Fick fallback)
    hb_query = f"""
    SELECT test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true AND test_item_name = 'Hemoglobin'
    ORDER BY report_time DESC NULLS LAST
    LIMIT 1
    """

    hb_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": hb_query}
    )

    hb_value = None
    hb_data = json.loads(hb_result)
    if hb_data and hb_data[0].get("result"):
        hb_rows = hb_data[0]["result"]
        if isinstance(hb_rows, list) and len(hb_rows) > 0:
            hb_value = parse_numeric(hb_rows[0]["test_result"])

    height_val = parse_numeric_or_none(vs.get("height"))
    weight_val = parse_numeric_or_none(vs.get("weight"))

    # If height/weight missing from vital_signs, try admission_record
    if height_val is None or weight_val is None:
        ar_query = f"""
        SELECT document_content, physical_examination, personal_history
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY admission_time DESC NULLS LAST
        LIMIT 1
        """
        ar_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": ar_query}
        )
        ar_data = json.loads(ar_result)
        if ar_data and ar_data[0].get("result"):
            ar_rows = ar_data[0]["result"]
            if isinstance(ar_rows, list) and len(ar_rows) > 0:
                ar = ar_rows[0]
                # Try to extract height/weight from text fields
                for field in ["document_content", "physical_examination", "personal_history"]:
                    text = ar.get(field, "") or ""
                    if height_val is None:
                        hm = re.search(r'height[:\s]+([\d.]+)\s*cm', text, re.IGNORECASE)
                        if hm:
                            height_val = float(hm.group(1))
                        else:
                            hm = re.search(r'(\d{2,3})\s*cm\b', text)
                            if hm:
                                height_val = float(hm.group(1))
                    if weight_val is None:
                        wm = re.search(r'weight[:\s]+([\d.]+)\s*kg(?!/m)', text, re.IGNORECASE)
                        if wm:
                            weight_val = float(wm.group(1))
                        else:
                            wm = re.search(r'(\d{2,3}\.?\d*)\s*kg(?!/m)', text)
                            if wm:
                                val = float(wm.group(1))
                                # Sanity check: weight should be 20-300 kg
                                if 20 <= val <= 300:
                                    weight_val = val
                    if height_val is not None and weight_val is not None:
                        break

    # Fallback: derive height from BMI if weight is available but height is not
    if height_val is None and weight_val is not None:
        bmi_val = None
        # Try to find BMI in admission record text fields
        if ar_data and ar_data[0].get("result"):
            ar_rows2 = ar_data[0]["result"]
            if isinstance(ar_rows2, list) and len(ar_rows2) > 0:
                for field in ["document_content", "physical_examination", "personal_history"]:
                    text = ar_rows2[0].get(field, "") or ""
                    bm = re.search(r'BMI\s*(?:approximately|approx|~)?\s*([\d.]+)', text, re.IGNORECASE)
                    if bm:
                        bmi_val = float(bm.group(1))
                        break
        if bmi_val is not None and bmi_val > 0:
            # height = sqrt(weight / BMI) * 100  (weight in kg, height in cm)
            height_val = math.sqrt(weight_val / bmi_val) * 100.0

    # Fallback: derive hemoglobin from hematocrit if hemoglobin not directly available
    if hb_value is None:
        hct_query = f"""
        SELECT test_result, unit
        FROM laboratory_result
        WHERE patient_id = '{patient_id}' AND is_valid = true
          AND (test_item_name = 'Hematocrit' OR test_item_name ILIKE '%hematocrit%')
        ORDER BY report_time DESC NULLS LAST
        LIMIT 1
        """
        hct_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": hct_query}
        )
        hct_data = json.loads(hct_result)
        if hct_data and hct_data[0].get("result"):
            hct_rows = hct_data[0]["result"]
            if isinstance(hct_rows, list) and len(hct_rows) > 0:
                hct_val = parse_numeric(hct_rows[0]["test_result"])
                # Standard conversion: Hb ≈ Hct / 2.941 (or Hct × 0.34)
                hb_value = hct_val / 2.941

    # Parse estimated CO from echo findings if available
    estimated_co = parse_estimated_co(echo_findings) if echo_findings else None

    return {
        "systolic_pressure": parse_numeric(vs["systolic_pressure"]),
        "diastolic_pressure": parse_numeric(vs["diastolic_pressure"]),
        "heart_rate": parse_numeric(vs["heart_rate"]),
        "height": height_val,
        "weight": weight_val,
        "hemoglobin": hb_value,
        "echo_findings": echo_findings,
        "echo_parsed": echo_parsed,
        "estimated_co": estimated_co,
    }


def calculate_cpo_echo(data: dict) -> dict:
    """
    Calculate Cardiac Power Output using echo-derived CO.

    When both LVOT and MV data are available (e.g., in aortic regurgitation),
    LVOT SV includes both forward and regurgitant flow, while MV SV represents
    true forward flow. Both total and forward CPO are calculated.

    When only LVOT data is available, calculates CPO based on LVOT-derived CO alone.

    Parameters
    ----------
    data : dict
        Must contain: systolic_pressure, diastolic_pressure, heart_rate,
                       echo_parsed (with lvot_diameter, lvot_vti; optionally mv_annulus, mv_vti)

    Returns
    -------
    dict with map, total_co, forward_co (if MV data), total_cpo, forward_cpo (if MV data), etc.
    """
    sbp = data["systolic_pressure"]
    dbp = data["diastolic_pressure"]
    hr = data["heart_rate"]
    height_cm = data["height"]
    weight_kg = data["weight"]
    ep = data["echo_parsed"]

    # Step 1: Mean Arterial Pressure
    map_val = dbp + (1.0 / 3.0) * (sbp - dbp)

    # Step 2: BSA (Mosteller)
    bsa = (height_cm * weight_kg / 3600.0) ** 0.5

    # Step 3: Echo-derived volumes
    lvot_d = ep["lvot_diameter"]
    lvot_vti = ep["lvot_vti"]

    # LVOT area and stroke volume
    lvot_area = math.pi * (lvot_d ** 2) / 4.0  # cm²
    total_sv = lvot_area * lvot_vti  # mL

    # Cardiac output from LVOT
    total_co = (total_sv * hr) / 1000.0  # L/min
    total_ci = total_co / bsa

    # Check for MV data
    has_mv = "mv_annulus" in ep and "mv_vti" in ep

    result = {
        "map": round(map_val, 1),
        "bsa": round(bsa, 2),
        "lvot_area": round(lvot_area, 2),
        "total_sv": round(total_sv, 1),
        "total_co": round(total_co, 2),
        "total_ci": round(total_ci, 2),
    }

    if has_mv:
        mv_d = ep["mv_annulus"]
        mv_vti = ep["mv_vti"]

        # MV inflow area and stroke volume
        mv_area = math.pi * (mv_d ** 2) / 4.0  # cm²
        mv_sv = mv_area * mv_vti  # mL

        # In aortic regurgitation (AR), the volumetric method assigns:
        #   Total SV (total diastolic filling) = MV SV (captures pulmonary venous
        #     return + regurgitant volume returning from aorta)
        #   Forward SV (net systemic forward flow) = LVOT SV (measures what
        #     actually passes through the aortic valve to the systemic circulation)
        # This is because AR regurgitant flow re-enters the LV during diastole,
        # inflating the MV-derived volume beyond what reaches the periphery.
        #
        # In the absence of AR (or in mitral regurgitation), the conventional
        # assignment is: Total SV = LVOT SV, Forward SV = MV SV.
        #
        # We detect the likely AR scenario by checking if MV SV > LVOT SV,
        # which should not occur in normal physiology or isolated MR.
        if mv_sv > total_sv:
            # Likely aortic regurgitation: MV captures total filling, LVOT captures forward flow
            total_sv_ar = mv_sv        # Total SV = MV inflow
            forward_sv_ar = total_sv   # Forward SV = LVOT flow
            regurg_vol = total_sv_ar - forward_sv_ar
            regurg_frac = (regurg_vol / total_sv_ar) * 100.0 if total_sv_ar > 0 else 0

            total_co_val = (total_sv_ar * hr) / 1000.0   # L/min
            forward_co_val = (forward_sv_ar * hr) / 1000.0  # L/min
            total_ci_val = total_co_val / bsa
            forward_ci_val = forward_co_val / bsa

            # Total CPO (using total CO - overestimates systemic perfusion in AR)
            total_cpo = (map_val * total_co_val) / 451.0
            # Forward CPO (using forward CO - reflects actual systemic perfusion)
            forward_cpo = (map_val * forward_co_val) / 451.0

            result.update({
                "total_sv": round(total_sv_ar, 1),
                "forward_sv": round(forward_sv_ar, 1),
                "regurg_vol": round(regurg_vol, 1),
                "regurg_frac": round(regurg_frac, 1),
                "total_co": round(total_co_val, 2),
                "forward_co": round(forward_co_val, 2),
                "total_ci": round(total_ci_val, 2),
                "forward_ci": round(forward_ci_val, 2),
                "total_cpo": round(total_cpo, 3),
                "forward_cpo": round(forward_cpo, 3),
                "ar_mode": True,
            })
        else:
            # Standard (non-AR) or MR scenario: LVOT = total SV, MV = forward SV
            forward_sv = mv_sv
            regurg_vol = total_sv - forward_sv
            regurg_frac = (regurg_vol / total_sv) * 100.0 if total_sv > 0 else 0

            forward_co = (forward_sv * hr) / 1000.0  # L/min
            forward_ci = forward_co / bsa

            total_cpo = (map_val * total_co) / 451.0
            forward_cpo = (map_val * forward_co) / 451.0

            result.update({
                "forward_sv": round(forward_sv, 1),
                "regurg_vol": round(regurg_vol, 1),
                "regurg_frac": round(regurg_frac, 1),
                "forward_co": round(forward_co, 2),
                "forward_ci": round(forward_ci, 2),
                "total_cpo": round(total_cpo, 3),
                "forward_cpo": round(forward_cpo, 3),
                "ar_mode": False,
            })
    else:
        # LVOT-only CPO
        total_cpo = (map_val * total_co) / 451.0
        result.update({
            "total_cpo": round(total_cpo, 3),
        })

    # PISA-based EROA if data available
    eroa_pisa = None
    if "pisa_radius" in ep and "aliasing_velocity" in ep and "peak_regurg_velocity" in ep:
        r = ep["pisa_radius"]
        va = ep["aliasing_velocity"]
        vmax = ep["peak_regurg_velocity"] * 100  # m/s → cm/s
        eroa_pisa = 2 * math.pi * (r ** 2) * (va / vmax)
        result["eroa_pisa"] = round(eroa_pisa, 2)

    return result


def calculate_cpo_echo_lvedd(data: dict) -> dict:
    """
    Calculate Cardiac Power Output using echo-derived CO from LV dimensions
    (Teichholz method) and regurgitant fraction/volume.

    This is used when LVOT/MV Doppler data is unavailable but LV dimensions
    (LVEDD, LVESD) and regurgitant parameters are available from the echo report.

    Parameters
    ----------
    data : dict
        Must contain: systolic_pressure, diastolic_pressure, heart_rate,
                       height (cm), weight (kg), echo_parsed (with lvedd, lvesd,
                       and regurgitant_volume or regurgitant_fraction)

    Returns
    -------
    dict with map, total_sv, forward_sv, regurg_vol, regurg_frac,
         total_co, forward_co, total_cpo, forward_cpo, etc.
    """
    sbp = data["systolic_pressure"]
    dbp = data["diastolic_pressure"]
    hr = data["heart_rate"]
    height_cm = data["height"]
    weight_kg = data["weight"]
    ep = data["echo_parsed"]

    # Step 1: Mean Arterial Pressure
    map_val = dbp + (1.0 / 3.0) * (sbp - dbp)

    # Step 2: BSA (Mosteller)
    bsa = (height_cm * weight_kg / 3600.0) ** 0.5

    # Step 3: Total SV from Teichholz method
    lvedd_cm = ep["lvedd"]  # cm
    lvesd_cm = ep["lvesd"]  # cm

    # Teichholz method: V = (7.0 / (2.4 + D)) * D^3
    edv = (7.0 / (2.4 + lvedd_cm)) * (lvedd_cm ** 3)  # mL
    esv = (7.0 / (2.4 + lvesd_cm)) * (lvesd_cm ** 3)  # mL
    total_sv = edv - esv  # mL

    # Step 4: Derive forward SV and regurgitant volume
    regurg_vol = None
    regurg_frac = None

    if "regurgitant_volume" in ep:
        regurg_vol = ep["regurgitant_volume"]
    if "regurgitant_fraction" in ep:
        regurg_frac = ep["regurgitant_fraction"] / 100.0  # convert to decimal

    # Teichholz method is known to underestimate SV in dilated ventricles
    # with regional wall motion abnormalities. When reported regurgitant
    # data exceeds Teichholz-derived SV, use regurgitant data to
    # back-calculate total SV instead.
    teichholz_valid = True
    if regurg_vol is not None and regurg_frac is not None:
        # Both regurgitant volume and fraction available
        # Back-calculate total SV from regurgitant data (more reliable)
        total_sv_from_regurg = regurg_vol / regurg_frac if regurg_frac > 0 else total_sv
        if regurg_vol > total_sv or (regurg_frac > 0 and total_sv * (1.0 - regurg_frac) < 0):
            # Teichholz SV is insufficient to account for regurgitation
            # Use regurgitant-derived total SV
            total_sv = total_sv_from_regurg
            teichholz_valid = False
        forward_sv = total_sv - regurg_vol
        regurg_frac_val = regurg_frac  # keep as decimal
    elif regurg_vol is not None:
        if regurg_vol > total_sv:
            # Cannot derive valid forward SV; need regurgitant fraction
            # Fall back to using regurgitant volume as minimum total SV estimate
            # (This is a data quality issue; flag it)
            total_sv = regurg_vol * 2  # rough estimate assuming ~50% RF
            teichholz_valid = False
        forward_sv = total_sv - regurg_vol
        regurg_frac_val = regurg_vol / total_sv if total_sv > 0 else 0
    elif regurg_frac is not None:
        if total_sv * (1.0 - regurg_frac) < 0:
            total_sv = 150.0  # default estimate for dilated LV
            teichholz_valid = False
        forward_sv = total_sv * (1.0 - regurg_frac)
        regurg_vol = total_sv - forward_sv
        regurg_frac_val = regurg_frac
    else:
        # No regurgitant data; treat as no significant regurgitation
        forward_sv = total_sv
        regurg_vol = 0.0
        regurg_frac_val = 0.0

    regurg_frac = regurg_frac_val

    # Step 5: Cardiac Outputs
    total_co = (total_sv * hr) / 1000.0   # L/min
    forward_co = (forward_sv * hr) / 1000.0  # L/min
    total_ci = total_co / bsa
    forward_ci = forward_co / bsa

    # Step 6: Cardiac Power Output
    total_cpo = (map_val * total_co) / 451.0   # Watts
    forward_cpo = (map_val * forward_co) / 451.0  # Watts

    result = {
        "map": round(map_val, 1),
        "bsa": round(bsa, 2),
        "lvedd": round(lvedd_cm, 2),
        "lvesd": round(lvesd_cm, 2),
        "edv": round(edv, 1),
        "esv": round(esv, 1),
        "edv_teichholz": round(edv, 1),
        "esv_teichholz": round(esv, 1),
        "total_sv": round(total_sv, 1),
        "forward_sv": round(forward_sv, 1),
        "regurg_vol": round(regurg_vol, 1),
        "regurg_frac": round(regurg_frac * 100.0, 1),
        "total_co": round(total_co, 2),
        "forward_co": round(forward_co, 2),
        "total_ci": round(total_ci, 2),
        "forward_ci": round(forward_ci, 2),
        "total_cpo": round(total_cpo, 3),
        "forward_cpo": round(forward_cpo, 3),
        "ar_mode": regurg_vol is not None and regurg_vol > 0,
        "teichholz_valid": teichholz_valid,
    }

    if "eroa" in ep:
        result["eroa"] = round(ep["eroa"], 2)

    return result


def calculate_cpo_fick(data: dict, sao2: float = 94.0, svo2: float = 48.0) -> dict:
    """
    Calculate Cardiac Power Output using Fick-derived CO.

    Parameters
    ----------
    data : dict
        Must contain: systolic_pressure, diastolic_pressure, heart_rate,
                       height (cm), weight (kg), hemoglobin (g/dL)
    sao2 : float
        Arterial oxygen saturation (%), default 94%
    svo2 : float
        Mixed venous oxygen saturation (%), default 48%

    Returns
    -------
    dict with map, co, ci, sv, cpo
    """
    sbp = data["systolic_pressure"]
    dbp = data["diastolic_pressure"]
    hr = data["heart_rate"]
    height_cm = data["height"]
    weight_kg = data["weight"]
    hb = data["hemoglobin"]

    # Step 1: Mean Arterial Pressure
    map_val = dbp + (1.0 / 3.0) * (sbp - dbp)

    # Step 2: Cardiac Output via Fick's Method
    # BSA (Mosteller)
    bsa = (height_cm * weight_kg / 3600.0) ** 0.5

    # Estimated VO2
    vo2 = 125.0 * bsa  # mL/min

    # Oxygen contents (mL/dL)
    cao2 = hb * 1.34 * (sao2 / 100.0)
    cvo2 = hb * 1.34 * (svo2 / 100.0)
    cav_o2 = cao2 - cvo2

    # Cardiac Output (L/min)
    co = vo2 / (cav_o2 * 10.0)

    # Cardiac Index (L/min/m²)
    ci = co / bsa

    # Stroke Volume (mL/beat)
    sv = (co * 1000.0) / hr

    # Step 3: Cardiac Power Output
    cpo = (map_val * co) / 451.0

    return {
        "map": round(map_val, 1),
        "co": round(co, 2),
        "ci": round(ci, 2),
        "sv": round(sv, 1),
        "cpo": round(cpo, 3),
        "bsa": round(bsa, 2),
        "cao2": round(cao2, 2),
        "cvo2": round(cvo2, 2),
        "cav_o2": round(cav_o2, 2),
        "vo2": round(vo2, 1),
    }


def calculate_cpo_direct(data: dict) -> dict:
    """
    Calculate Cardiac Power Output using a directly estimated CO
    (e.g., from echo report stating 'Estimated cardiac output ~2.0 L/min').

    Parameters
    ----------
    data : dict
        Must contain: systolic_pressure, diastolic_pressure, estimated_co
        Optionally: heart_rate (for SV calculation), height, weight (for BSA/CI)

    Returns
    -------
    dict with map, co, cpo, and optionally ci, sv, bsa
    """
    sbp = data["systolic_pressure"]
    dbp = data["diastolic_pressure"]
    co = data["estimated_co"]

    # Step 1: Mean Arterial Pressure
    map_val = dbp + (1.0 / 3.0) * (sbp - dbp)

    # Step 2: Cardiac Power Output
    cpo = (map_val * co) / 451.0

    result = {
        "map": round(map_val, 1),
        "co": round(co, 2),
        "cpo": round(cpo, 3),
    }

    # Optional: BSA and CI if height/weight available
    height_cm = data.get("height")
    weight_kg = data.get("weight")
    if height_cm and weight_kg:
        bsa = (height_cm * weight_kg / 3600.0) ** 0.5
        ci = co / bsa
        result["bsa"] = round(bsa, 2)
        result["ci"] = round(ci, 2)

    # Optional: SV if heart_rate available
    hr = data.get("heart_rate")
    if hr:
        sv = (co * 1000.0) / hr
        result["sv"] = round(sv, 1)

    return result


def interpret_cpo(cpo: float) -> str:
    """Return clinical interpretation of CPO value."""
    if cpo >= 0.6:
        return "Adequate cardiac power; lower mortality risk"
    elif cpo >= 0.53:
        return "Moderately depressed; close monitoring needed"
    elif cpo >= 0.44:
        return "Severely depressed; high mortality risk; consider MCS"
    else:
        return "Critically depressed; very high mortality; MCS strongly considered"


async def main():
    parser = argparse.ArgumentParser(description="Cardiac Power Output (CPO) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--sao2", type=float, default=94.0, help="Arterial O2 saturation (%%)")
    parser.add_argument("--svo2", type=float, default=48.0, help="Mixed venous O2 saturation (%%)")
    parser.add_argument("--estimated_co", type=float, default=None, help="Clinician-estimated cardiac output in L/min (overrides echo/Fick methods)")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_patient_data(args.patient_id, manager)

        # Override with clinician-supplied estimated CO if provided
        if args.estimated_co is not None:
            data["estimated_co"] = args.estimated_co

        ep = data.get("echo_parsed", {})
        has_lvot_echo = "lvot_diameter" in ep and "lvot_vti" in ep
        has_lvedd = "lvedd" in ep and "lvesd" in ep

        print("=" * 65)
        print("CARDIAC POWER OUTPUT (CPO) CALCULATION")
        print("=" * 65)
        print(f"Patient ID:       {args.patient_id}")
        print(f"SBP:              {data['systolic_pressure']:.0f} mmHg")
        print(f"DBP:              {data['diastolic_pressure']:.0f} mmHg")
        print(f"Heart Rate:       {data['heart_rate']:.0f} bpm")
        print(f"Height:           {data['height']:.1f} cm" if data['height'] else "Height:           N/A")
        print(f"Weight:           {data['weight']:.1f} kg" if data['weight'] else "Weight:           N/A")

        if has_lvot_echo:
            # Echo-based CPO calculation (LVOT/MV Doppler method)
            results = calculate_cpo_echo(data)
            has_mv = 'forward_sv' in results

            print("-" * 65)
            print("ECHO-DERIVED HEMODYNAMIC DATA (LVOT/MV Doppler Method)")
            print("-" * 65)
            print(f"LVOT diameter:    {ep.get('lvot_diameter', 'N/A')} cm")
            print(f"LVOT VTI:         {ep.get('lvot_vti', 'N/A')} cm")
            if has_mv:
                print(f"MV annulus:       {ep.get('mv_annulus', 'N/A')} cm")
                print(f"MV VTI:           {ep.get('mv_vti', 'N/A')} cm")
            if results.get('eroa_pisa') is not None:
                print(f"EROA (PISA):      {results['eroa_pisa']:.2f} cm²")
            print(f"LVOT area:        {results['lvot_area']:.2f} cm²")
            print("-" * 65)
            print(f"MAP:              {results['map']:.1f} mmHg")
            print(f"BSA:              {results['bsa']:.2f} m²")
            print("-" * 65)
            ar_mode = results.get('ar_mode', False)
            if ar_mode:
                print(f"Total SV (MV):    {results['total_sv']:.1f} mL/beat")
                print(f"Forward SV (LVOT):{results['forward_sv']:.1f} mL/beat")
            else:
                print(f"Total SV (LVOT):  {results['total_sv']:.1f} mL/beat")
            if has_mv:
                if not ar_mode:
                    print(f"Forward SV (MV):  {results['forward_sv']:.1f} mL/beat")
                print(f"Regurgitant Vol:  {results['regurg_vol']:.1f} mL/beat")
                print(f"Regurgitant Frac: {results['regurg_frac']:.1f}%")
            print("-" * 65)
            print(f"Total CO:         {results['total_co']:.2f} L/min")
            if has_mv:
                print(f"Forward CO:       {results['forward_co']:.2f} L/min")
            print(f"Total CI:         {results['total_ci']:.2f} L/min/m²")
            if has_mv:
                print(f"Forward CI:       {results['forward_ci']:.2f} L/min/m²")
            print("=" * 65)
            print(f"Total CPO:        {results['total_cpo']:.3f} Watts")
            print(f"  Interpretation: {interpret_cpo(results['total_cpo'])}")
            if has_mv:
                print(f"Forward CPO:      {results['forward_cpo']:.3f} Watts")
                print(f"  Interpretation: {interpret_cpo(results['forward_cpo'])}")
                print("=" * 65)
                print()
                if ar_mode:
                    print("NOTE: In aortic regurgitation, MV inflow captures total diastolic")
                    print("filling (pulmonary venous return + regurgitant volume), so Total CO")
                    print("(MV-derived) overestimates systemic perfusion. Forward CO (LVOT-derived)")
                    print("reflects actual net forward output. Forward CPO is the clinically")
                    print("relevant metric for assessing systemic perfusion in AR.")
                else:
                    print("NOTE: Total CO (LVOT-derived) represents total stroke output.")
                    print("Forward CO (MV-derived) represents systemic forward flow.")
                    print("Forward CPO better reflects actual systemic perfusion in MR.")
            print("=" * 65)

        elif has_lvedd:
            # LVEDD/LVESD-based CPO calculation (Teichholz method)
            results = calculate_cpo_echo_lvedd(data)

            print("-" * 65)
            print("ECHO-DERIVED HEMODYNAMIC DATA (Teichholz/LV Dimension Method)")
            print("-" * 65)
            print(f"LVEDD:            {results['lvedd']:.2f} cm ({results['lvedd']*10:.0f} mm)")
            print(f"LVESD:            {results['lvesd']:.2f} cm ({results['lvesd']*10:.0f} mm)")
            print(f"EDV (Teichholz):  {results['edv_teichholz']:.1f} mL")
            print(f"ESV (Teichholz):  {results['esv_teichholz']:.1f} mL")
            if not results.get('teichholz_valid', True):
                print(f"  WARNING: Teichholz SV ({results['edv_teichholz'] - results['esv_teichholz']:.1f} mL) underestimated")
                print(f"  due to dilated LV. Total SV back-calculated from regurgitant data.")
            if results.get('eroa') is not None:
                print(f"EROA (reported):  {results['eroa']:.2f} cm²")
            print("-" * 65)
            print(f"MAP:              {results['map']:.1f} mmHg")
            print(f"BSA:              {results['bsa']:.2f} m²")
            print("-" * 65)
            ar_mode = results.get('ar_mode', False)
            print(f"Total SV (LV):    {results['total_sv']:.1f} mL/beat")
            print(f"Forward SV:       {results['forward_sv']:.1f} mL/beat")
            print(f"Regurgitant Vol:  {results['regurg_vol']:.1f} mL/beat")
            print(f"Regurgitant Frac: {results['regurg_frac']:.1f}%")
            print("-" * 65)
            print(f"Total CO:         {results['total_co']:.2f} L/min")
            print(f"Forward CO:       {results['forward_co']:.2f} L/min")
            print(f"Total CI:         {results['total_ci']:.2f} L/min/m²")
            print(f"Forward CI:       {results['forward_ci']:.2f} L/min/m²")
            print("=" * 65)
            print(f"Total CPO:        {results['total_cpo']:.3f} Watts")
            print(f"  Interpretation: {interpret_cpo(results['total_cpo'])}")
            print(f"Forward CPO:      {results['forward_cpo']:.3f} Watts")
            print(f"  Interpretation: {interpret_cpo(results['forward_cpo'])}")
            print("=" * 65)
            print()
            if ar_mode:
                print("NOTE: Total CPO (based on total LV SV) overestimates systemic perfusion")
                print("in aortic regurgitation because it includes regurgitant flow that never")
                print("reaches the systemic circulation. Forward CPO (based on forward SV)")
                print("reflects actual net forward output and is the clinically relevant metric.")
                print("A forward CPO < 0.6 W in acute severe AR confirms cardiogenic shock")
                print("physiology and should prompt urgent surgical intervention.")
            print("=" * 65)

        elif data.get("estimated_co") is not None:
            # Direct CO estimate from echo (e.g., 'Estimated cardiac output ~2.0 L/min')
            results = calculate_cpo_direct(data)

            print("-" * 65)
            print("ECHO-ESTIMATED CARDIAC OUTPUT METHOD")
            print("-" * 65)
            print(f"Estimated CO:     {results['co']:.2f} L/min (from echo report)")
            print("-" * 65)
            print(f"MAP:              {results['map']:.1f} mmHg")
            if 'bsa' in results:
                print(f"BSA:              {results['bsa']:.2f} m²")
            if 'sv' in results:
                print(f"SV (derived):     {results['sv']:.1f} mL/beat")
            if 'ci' in results:
                print(f"CI:               {results['ci']:.2f} L/min/m²")
            print("=" * 65)
            print(f"CPO:              {results['cpo']:.3f} Watts")
            print(f"  Interpretation: {interpret_cpo(results['cpo'])}")
            print("=" * 65)
            print()
            print("NOTE: CPO calculated from echo-estimated cardiac output.")
            print("This method uses a clinician-estimated CO rather than Doppler-derived")
            print("or Fick-calculated values. Precision may be limited.")
            print("=" * 65)

        elif data["hemoglobin"] is not None and data["height"] is not None and data["weight"] is not None:
            # Fick-based CPO calculation (fallback)
            results = calculate_cpo_fick(data, sao2=args.sao2, svo2=args.svo2)

            print(f"Hemoglobin:       {data['hemoglobin']:.1f} g/dL")
            print(f"SaO2:             {args.sao2:.0f}%")
            print(f"SvO2:             {args.svo2:.0f}%")
            print("-" * 65)
            print(f"BSA:              {results['bsa']:.2f} m²")
            print(f"VO2 (est):        {results['vo2']:.1f} mL/min")
            print(f"CaO2:             {results['cao2']:.2f} mL/dL")
            print(f"CvO2:             {results['cvo2']:.2f} mL/dL")
            print(f"C(a-v)O2:         {results['cav_o2']:.2f} mL/dL")
            print("-" * 65)
            print(f"MAP:              {results['map']:.1f} mmHg")
            print(f"CO (Fick):        {results['co']:.2f} L/min")
            print(f"CI:               {results['ci']:.2f} L/min/m²")
            print(f"SV:               {results['sv']:.1f} mL/beat")
            print("=" * 65)
            print(f"CPO:              {results['cpo']:.3f} Watts")
            print(f"  Interpretation: {interpret_cpo(results['cpo'])}")
            print("=" * 65)

        else:
            print("ERROR: Insufficient data. Need either echo LVOT/MV data, LVEDD/LVESD")
            print("with regurgitant parameters, or hemoglobin for Fick method.")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
