#!/usr/bin/env python3
"""
Forrester HF Class Calculator

Classifies acute heart failure patients into 4 hemodynamic profiles
(Warm-Dry, Warm-Wet, Cold-Dry, Cold-Wet) based on PCWP and Cardiac Index
thresholds, as originally described by Forrester et al. in 1976.

Data sources: examination_report (invasive hemodynamic assessments),
laboratory_result, and echocardiographic data. Falls back to echo-derived
estimates when invasive data is unavailable.
"""

import argparse
import asyncio
import json
import math
import os
import re

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    # Parse the result
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    # Helper: check if a dict is an actual data row (not a status wrapper)
    def is_data_row(item):
        if not isinstance(item, dict):
            return False
        keys = set(item.keys())
        # Status wrappers only have sql_id and result keys
        if keys <= {"sql_id", "result"}:
            return False
        return True

    # Helper: extract data rows from a nested structure
    def extract_rows(data):
        if isinstance(data, list):
            rows = []
            for item in data:
                if isinstance(item, dict):
                    if is_data_row(item):
                        rows.append(item)
                    elif "result" in item:
                        inner = item["result"]
                        if isinstance(inner, str):
                            try:
                                inner = json.loads(inner)
                            except (json.JSONDecodeError, TypeError):
                                continue
                        if isinstance(inner, list):
                            rows.extend(extract_rows(inner))
                        elif isinstance(inner, dict) and is_data_row(inner):
                            rows.append(inner)
            return rows
        elif isinstance(data, dict):
            if is_data_row(data):
                return [data]
            elif "result" in data:
                return extract_rows(data["result"])
        return []

    return extract_rows(parsed)


def parse_pcwp_from_text(text: str):
    """Extract PCWP value from free-text findings."""
    patterns = [
        r'[Pp]ulmonary capillary wedge pressure\s*(?:[:=~)]?\s*)([\d.]+)',
        r'PCWP\s*(?:\)?\s*[:=~]?\s*)([\d.]+)',
        r'wedge pressure\s*(?:[:=~)]?\s*)([\d.]+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return float(match.group(1))
    return None


def parse_ci_from_text(text: str):
    """Extract Cardiac Index value from free-text findings."""
    patterns = [
        r'[Cc]ardiac index\s*(?:[:=~]?\s*)(?:approximately\s*)?([\d.]+)\s*L/min/m',
        r'CI\s*(?:[:=~]?\s*)(?:approximately\s*)?([\d.]+)\s*L/min/m',
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return float(match.group(1))
    return None


def safe_float(rows, key, index=0):
    """Safely extract a float value from query result rows."""
    if not rows or not isinstance(rows, list):
        return None
    if index >= len(rows):
        return None
    row = rows[index]
    if not isinstance(row, dict) or key not in row:
        return None
    try:
        return float(row[key])
    except (ValueError, TypeError):
        return None


async def main(patient_id: str):
    """Main calculation function."""

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        pcwp = None
        cardiac_index = None
        pcwp_source = "N/A"
        ci_source = "N/A"

        # ── Step 1: Search examination_report for invasive hemodynamic data ──
        hemodynamic_query = f"""
        SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND is_valid = true
          AND (exam_type ILIKE '%Hemodynamic%'
               OR exam_item_name ILIKE '%Hemodynamic%'
               OR exam_item_name ILIKE '%Invasive%'
               OR exam_item_name ILIKE '%PA catheter%'
               OR exam_item_name ILIKE '%Swan%'
               OR exam_findings ILIKE '%wedge%'
               OR exam_findings ILIKE '%PCWP%'
               OR exam_findings ILIKE '%filling pressure%'
               OR exam_findings ILIKE '%cardiac index%'
               OR exam_findings ILIKE '%cardiac output%')
        ORDER BY report_time DESC
        LIMIT 5
        """
        hemodynamic_rows = await execute_sql(manager, hemodynamic_query)

        for row in hemodynamic_rows:
            findings = row.get("exam_findings", "") or ""
            conclusion = row.get("exam_conclusion", "") or ""
            combined_text = findings + " " + conclusion
            exam_type = row.get("exam_type", "") or ""
            exam_item = row.get("exam_item_name", "") or ""

            if pcwp is None:
                pcwp = parse_pcwp_from_text(combined_text)
                if pcwp is not None:
                    pcwp_source = "Invasive hemodynamic study" if "hemodynamic" in exam_type.lower() or "swan" in exam_type.lower() or "catheter" in exam_item.lower() else "Echocardiogram (reported values)"

            if cardiac_index is None:
                cardiac_index = parse_ci_from_text(combined_text)
                if cardiac_index is not None:
                    ci_source = "Invasive hemodynamic study" if "hemodynamic" in exam_type.lower() or "swan" in exam_type.lower() or "catheter" in exam_item.lower() else "Echocardiogram (reported values)"

            if pcwp is not None and cardiac_index is not None:
                break

        # ── Step 2: Fallback - search laboratory_result for PCWP ──
        if pcwp is None:
            pcwp_query = f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (test_item_name ILIKE '%Pulmonary Capillary Wedge%'
                   OR test_item_name ILIKE '%PCWP%'
                   OR test_item_name ILIKE '%wedge%')
            ORDER BY report_time DESC
            LIMIT 1
            """
            pcwp_rows = await execute_sql(manager, pcwp_query)
            pcwp = safe_float(pcwp_rows, "test_result")
            if pcwp is not None:
                pcwp_source = "Laboratory result"

        # ── Step 2.5: Fallback - estimate PCWP from echocardiographic E/e' ratio ──
        if pcwp is None:
            echo_query = f"""
            SELECT exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (exam_type ILIKE '%Ultrasound%'
                   OR exam_item_name ILIKE '%Echo%'
                   OR exam_item_name ILIKE '%echocardi%')
            ORDER BY report_time DESC
            LIMIT 5
            """
            echo_rows = await execute_sql(manager, echo_query)

            for row in echo_rows:
                findings = row.get("exam_findings", "") or ""
                conclusion = row.get("exam_conclusion", "") or ""
                combined = findings + " " + conclusion

                # Try to extract explicit PCWP estimate from echo report
                if pcwp is None:
                    pcwp = parse_pcwp_from_text(combined)
                    if pcwp is not None:
                        pcwp_source = "Echocardiogram (explicit estimate)"

                # Try to extract E/e' ratio and derive PCWP via Nagueh formula
                if pcwp is None:
                    ee_match = re.search(r"E/[Ee]'\s*(?:[:=~]?\s*)([\d.]+)", combined, re.IGNORECASE)
                    if ee_match:
                        ee_ratio = float(ee_match.group(1))
                        # Nagueh formula: PCWP = 1.24 * E/e' + 1.9
                        pcwp = 1.24 * ee_ratio + 1.9
                        pcwp_source = f"Echocardiogram (Nagueh formula from E/e'={ee_ratio:.1f})"

                if pcwp is not None:
                    break

        # ── Step 3: Fallback - search laboratory_result for Cardiac Index ──
        if cardiac_index is None:
            ci_query = f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (test_item_name ILIKE '%Cardiac Index%'
                   OR test_item_name ILIKE '%CI%')
            ORDER BY report_time DESC
            LIMIT 1
            """
            ci_rows = await execute_sql(manager, ci_query)
            cardiac_index = safe_float(ci_rows, "test_result")
            if cardiac_index is not None:
                ci_source = "Laboratory result"

        # ── Step 3.5: Fallback - derive CI from echocardiographic LVOT/VTI data ──
        if cardiac_index is None:
            echo_ci_query = f"""
            SELECT exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (exam_type ILIKE '%Ultrasound%'
                   OR exam_item_name ILIKE '%Echo%'
                   OR exam_item_name ILIKE '%echocardi%')
            ORDER BY report_time DESC
            LIMIT 5
            """
            echo_ci_rows = await execute_sql(manager, echo_ci_query)

            lvot_diameter = None  # cm
            vti = None            # cm
            hr = None             # bpm

            for row in echo_ci_rows:
                findings = row.get("exam_findings", "") or ""
                conclusion = row.get("exam_conclusion", "") or ""
                combined = findings + " " + conclusion

                # Try to extract explicit CI from echo report
                if cardiac_index is None:
                    cardiac_index = parse_ci_from_text(combined)
                    if cardiac_index is not None:
                        ci_source = "Echocardiogram (reported)"
                        break

                # Extract LVOT diameter (mm -> cm)
                if lvot_diameter is None:
                    lvot_match = re.search(
                        r'LVOT[^\n]*?diameter\s*(?:[:=~]?\s*)([\d.]+)\s*mm',
                        combined, re.IGNORECASE
                    )
                    if not lvot_match:
                        lvot_match = re.search(
                            r'LVOT[^\n]*?(?:diameter|D)\s*(?:[:=~]?\s*)([\d.]+)\s*mm',
                            combined, re.IGNORECASE
                        )
                    if lvot_match:
                        lvot_diameter = float(lvot_match.group(1)) / 10  # mm to cm

                # Extract VTI (cm)
                if vti is None:
                    vti_match = re.search(
                        r'VTI\s*(?:[:=~]?\s*)([\d.]+)\s*cm',
                        combined, re.IGNORECASE
                    )
                    if vti_match:
                        vti = float(vti_match.group(1))

                # Extract heart rate
                if hr is None:
                    hr_match = re.search(
                        r'(?:heart rate|HR)\s*(?:[:=~]?\s*)([\d.]+)\s*(?:bpm|beats)?',
                        combined, re.IGNORECASE
                    )
                    if hr_match:
                        hr = float(hr_match.group(1))

            # Fallback: get HR from vital_signs if not found in echo
            if hr is None and lvot_diameter and vti:
                hr_vs_query = f"""
                SELECT heart_rate
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                  AND is_valid = true
                  AND heart_rate IS NOT NULL
                ORDER BY measure_time DESC
                LIMIT 1
                """
                hr_rows = await execute_sql(manager, hr_vs_query)
                hr = safe_float(hr_rows, "heart_rate")

            # If we have LVOT, VTI, and HR, calculate CI
            if cardiac_index is None and lvot_diameter and vti and hr:
                # Get height and weight for BSA
                vs_query = f"""
                SELECT height, weight
                FROM vital_signs
                WHERE patient_id = '{patient_id}'
                  AND is_valid = true
                  AND height IS NOT NULL AND weight IS NOT NULL
                ORDER BY measure_time DESC
                LIMIT 1
                """
                vs_rows = await execute_sql(manager, vs_query)
                height_cm = safe_float(vs_rows, "height")
                weight_kg = safe_float(vs_rows, "weight")

                if height_cm and weight_kg:
                    # BSA via Mosteller formula
                    bsa = math.sqrt((height_cm * weight_kg) / 3600)
                    # SV = π × (LVOT_diameter/2)² × VTI
                    lvot_area = math.pi * (lvot_diameter / 2) ** 2
                    sv = lvot_area * vti  # mL
                    co = sv * hr / 1000   # L/min
                    cardiac_index = co / bsa  # L/min/m²
                    ci_source = f"Echocardiogram (LVOT={lvot_diameter*10:.0f}mm, VTI={vti:.0f}cm, HR={hr:.0f}bpm)"

        # ── Step 4: If CI still not available, compute via Fick method ──
        if cardiac_index is None:
            # Get hemoglobin
            hb_query = f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (test_item_name ILIKE '%hemoglobin%' OR test_item_name ILIKE '%Hb%')
            ORDER BY report_time DESC
            LIMIT 1
            """
            hb_rows = await execute_sql(manager, hb_query)
            hb = safe_float(hb_rows, "test_result")

            # Get SaO2
            sao2_query = f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (test_item_name ILIKE '%Arterial O2 Saturation%'
                   OR test_item_name ILIKE '%SaO2%'
                   OR test_item_name ILIKE '%arterial%sat%'
                   OR test_item_name ILIKE '%Oxyhemoglobin%')
            ORDER BY report_time DESC
            LIMIT 1
            """
            sao2_rows = await execute_sql(manager, sao2_query)
            sao2 = safe_float(sao2_rows, "test_result")

            # Get SvO2
            svo2_query = f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND (test_item_name ILIKE '%Mixed Venous O2 Saturation%'
                   OR test_item_name ILIKE '%SvO2%'
                   OR test_item_name ILIKE '%mixed venous%')
            ORDER BY report_time DESC
            LIMIT 1
            """
            svo2_rows = await execute_sql(manager, svo2_query)
            svo2 = safe_float(svo2_rows, "test_result")

            # Get height and weight for BSA
            vs_query = f"""
            SELECT height, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
              AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time DESC
            LIMIT 1
            """
            vs_rows = await execute_sql(manager, vs_query)
            height_cm = safe_float(vs_rows, "height")
            weight_kg = safe_float(vs_rows, "weight")

            # Fick calculation
            if hb and sao2 is not None and svo2 is not None and height_cm and weight_kg:
                # BSA via Mosteller formula
                bsa = math.sqrt((height_cm * weight_kg) / 3600)

                # avDO2 (mL O2/dL)
                av_do2 = hb * 1.34 * ((sao2 - svo2) / 100)

                # Assumed VO2 = 125 mL O2/min (standard for bedside Fick)
                vo2 = 125.0

                # Fick CO = VO2 / (avDO2 * 10)
                co = vo2 / (av_do2 * 10)
                cardiac_index = co / bsa
                ci_source = "Fick method"
            else:
                print("ERROR: Insufficient data for Fick CO calculation")
                return

        # ── Step 5: Validate ──
        if pcwp is None:
            print("ERROR: Could not retrieve PCWP data for patient " + patient_id)
            return
        if cardiac_index is None:
            print("ERROR: Could not retrieve Cardiac Index data for patient " + patient_id)
            return

        # ── Step 6: Classify Forrester Profile ──
        PCWP_THRESHOLD = 18.0
        CI_THRESHOLD = 2.2

        congested = pcwp > PCWP_THRESHOLD
        hypoperfused = cardiac_index <= CI_THRESHOLD

        if not congested and not hypoperfused:
            forrester_class = "I"
            clinical_profile = "Warm-Dry"
        elif congested and not hypoperfused:
            forrester_class = "II"
            clinical_profile = "Warm-Wet"
        elif not congested and hypoperfused:
            forrester_class = "III"
            clinical_profile = "Cold-Dry"
        else:
            forrester_class = "IV"
            clinical_profile = "Cold-Wet"

        congestion_status = "Wet (Congested)" if congested else "Dry (Not Congested)"
        perfusion_status = "Cold (Hypoperfused)" if hypoperfused else "Warm (Adequate Perfusion)"

        # ── Step 7: Output Results ──
        print("=" * 60)
        print("FORRESTER HF CLASSIFICATION")
        print("=" * 60)
        print(f"Patient ID:                     {patient_id}")
        print(f"PCWP:                           {pcwp:.1f} mmHg (threshold: {PCWP_THRESHOLD:.0f} mmHg)")
        print(f"  Source:                        {pcwp_source}")
        print(f"Cardiac Index:                  {cardiac_index:.2f} L/min/m² (threshold: {CI_THRESHOLD:.1f} L/min/m²)")
        print(f"  Source:                        {ci_source}")
        print(f"")
        print(f"Congestion (PCWP > {PCWP_THRESHOLD:.0f}):         {'Yes - Wet' if congested else 'No - Dry'}")
        print(f"Hypoperfusion (CI ≤ {CI_THRESHOLD:.1f}):       {'Yes - Cold' if hypoperfused else 'No - Warm'}")
        print(f"")
        print(f"Forrester Class:                {forrester_class}")
        print(f"Clinical Profile:               {clinical_profile}")
        print(f"Congestion Status:              {congestion_status}")
        print(f"Perfusion Status:               {perfusion_status}")
        print(f"")
        print(f"INTERPRETATION:")
        if forrester_class == "I":
            print("  Compensated - no congestion or hypoperfusion.")
            print("  Mortality ~3% (original cohort).")
        elif forrester_class == "II":
            print("  Congested but adequate forward flow.")
            print("  Therapy: Diuretics and/or vasodilators.")
            print("  Mortality ~9% (original cohort).")
        elif forrester_class == "III":
            print("  Hypoperfused without congestion.")
            print("  Therapy: Inotropes and/or cautious fluid challenge.")
            print("  Mortality ~23% (original cohort).")
        elif forrester_class == "IV":
            print("  Both congested and hypoperfused - worst prognosis.")
            print("  Therapy: Inotropes + diuretics ± mechanical support.")
            print("  Mortality ~51% (original cohort).")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Forrester HF Class Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
