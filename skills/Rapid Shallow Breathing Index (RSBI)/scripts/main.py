#!/usr/bin/env python3
"""
Rapid Shallow Breathing Index (RSBI) Calculator

Calculates RSBI = respiratory_rate / tidal_volume(L) to assess
readiness for weaning from mechanical ventilation.

When direct tidal volume measurement is unavailable, estimates Vt
based on ideal body weight (IBW) using patient height and gender.
Falls back to measured VT from admission_record when height is unavailable.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_rows(result) -> list:
    """Extract row dicts from MCP SQL result.

    Handles various formats including empty results.
    """
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []
    if not result:
        return []
    if isinstance(result, dict) and 'result' in result:
        r = result['result']
        # Handle string result (e.g. "No results returned.")
        if isinstance(r, str):
            return []
        if isinstance(r, list):
            return r
        return []
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and 'result' in first:
            r = first['result']
            # Handle string result (e.g. "No results returned.")
            if isinstance(r, str):
                return []
            if isinstance(r, list):
                return r
            return []
        # Already a list of row dicts
        return result
    return []


def parse_measured_vt(text: str) -> float:
    """Parse measured tidal volume from admission_record text.
    Looks for patterns like 'measured VT 380 mL'.
    Returns VT in mL or None if not found.
    """
    if not text:
        return None
    match = re.search(r'measured VT\s+(\d+(?:\.\d+)?)\s*mL', text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    match = re.search(r'exhaled VT\s+(\d+(?:\.\d+)?)\s*mL', text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    # Also try generic tidal volume pattern
    match = re.search(r'tidal volume\s+(\d+(?:\.\d+)?)\s*mL', text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    match = re.search(r'VT\s+(\d+(?:\.\d+)?)\s*mL', text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    return None


def parse_breathe_field(breathe_str: str) -> float:
    """Parse respiratory rate from the breathe field.
    Handles formats like '22 /min', '28 /min', '22 /min (SBT CPAP 5/PS 5, FiO2 40%)'.
    Returns RR as float or None if not parseable.
    """
    if not breathe_str:
        return None
    match = re.search(r'(\d+(?:\.\d+)?)\s*/min', breathe_str)
    if match:
        return float(match.group(1))
    # Try just a number
    match = re.search(r'^(\d+(?:\.\d+)?)', breathe_str.strip())
    if match:
        return float(match.group(1))
    return None


def parse_weight_kg(weight_str: str) -> float:
    """Parse weight from vital_signs weight field.
    Handles formats like '80 kg'.
    Returns weight in kg or None.
    """
    if not weight_str:
        return None
    match = re.search(r'(\d+(?:\.\d+)?)', str(weight_str))
    if match:
        return float(match.group(1))
    return None


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient data from EHR database for RSBI calculation."""

    # Get vital signs (respiratory rate, height)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breathe, pulse, heart_rate, height, weight, vs_id
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY vs_id DESC
            """
        }
    )
    vs_rows = extract_rows(vs_result)
    if not vs_rows:
        raise ValueError(f"No vital signs found for patient {patient_id}")

    # Get patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT gender, patient_age
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 1
            """
        }
    )
    patient_rows = extract_rows(patient_result)
    if not patient_rows:
        raise ValueError(f"No patient information found for patient {patient_id}")

    # Get diagnostic info
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )
    diag_rows = extract_rows(diag_result)

    # Get order info
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            """
        }
    )
    order_rows = extract_rows(order_result)

    # Try anesthesia_record for height
    height_from_anesthesia = None
    anesthesia_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight
            FROM anethesia_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 1
            """
        }
    )
    anesthesia_rows = extract_rows(anesthesia_result)
    if anesthesia_rows and isinstance(anesthesia_rows[0], dict):
        h = anesthesia_rows[0].get("height")
        if h is not None:
            try:
                height_from_anesthesia = float(h)
            except (ValueError, TypeError):
                height_from_anesthesia = None

    # Try admission_record for measured VT
    measured_vt_ml = None
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT special_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 1
            """
        }
    )
    admit_rows = extract_rows(admit_result)
    if admit_rows and isinstance(admit_rows[0], dict):
        spec_exam = admit_rows[0].get("special_examination", "") or ""
        measured_vt_ml = parse_measured_vt(spec_exam)

    # Try lab results for measured VT
    if measured_vt_ml is None:
        vt_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT test_item_name, test_result, unit
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (LOWER(test_item_name) LIKE '%tidal%'
                       OR LOWER(test_item_name) LIKE '%exhaled tidal%'
                       OR LOWER(test_item_name) LIKE '%vt%')
                """
            }
        )
        vt_rows = extract_rows(vt_result)
        if vt_rows and isinstance(vt_rows[0], dict):
            try:
                measured_vt_ml = float(vt_rows[0]["test_result"])
            except (ValueError, TypeError):
                measured_vt_ml = None

    # Try examination_report for measured VT (ventilator mechanics)
    if measured_vt_ml is None:
        exam_vt_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_findings, exam_item_name
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (LOWER(exam_item_name) LIKE '%ventilat%'
                       OR LOWER(exam_item_name) LIKE '%mechanic%'
                       OR LOWER(exam_findings) LIKE '%tidal%'
                       OR LOWER(exam_findings) LIKE '%vt%')
                """
            }
        )
        exam_vt_rows = extract_rows(exam_vt_result)
        if exam_vt_rows and isinstance(exam_vt_rows[0], dict):
            findings = exam_vt_rows[0].get("exam_findings", "") or ""
            # Try to find set VT or exhaled VT pattern
            for pattern in [r'[Ss]et VT\s+(\d+(?:\.\d+)?)\s*mL',
                           r'[Ee]xhaled VT\s+(\d+(?:\.\d+)?)\s*mL',
                           r'VT\s+(\d+(?:\.\d+)?)\s*mL',
                           r'tidal volume\s+(\d+(?:\.\d+)?)\s*mL']:
                match = re.search(pattern, findings, re.IGNORECASE)
                if match:
                    measured_vt_ml = float(match.group(1))
                    break

    # Try examination_report for measured VT (ventilator mechanics)
    if measured_vt_ml is None:
        exam_vt_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (LOWER(exam_item_name) LIKE '%ventilator%'
                       OR LOWER(exam_item_name) LIKE '%mechanics%'
                       OR LOWER(report_name) LIKE '%ventilator%')
                """
            }
        )
        exam_vt_rows = extract_rows(exam_vt_result)
        if exam_vt_rows and isinstance(exam_vt_rows[0], dict):
            findings = exam_vt_rows[0].get("exam_findings", "") or ""
            # Try to parse exhaled VT or set VT from findings
            match = re.search(r'exhaled VT[^0-9]*(\d+(?:\.\d+)?)\s*mL', findings, re.IGNORECASE)
            if match:
                measured_vt_ml = float(match.group(1))
            if measured_vt_ml is None:
                match = re.search(r'Set VT[^0-9]*(\d+(?:\.\d+)?)\s*mL', findings, re.IGNORECASE)
                if match:
                    measured_vt_ml = float(match.group(1))

    # Try lab results for SBT respiratory rate
    sbt_rr = None
    sbt_rr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (LOWER(test_item_name) LIKE '%respiratory rate%'
                   OR LOWER(test_item_name) LIKE '%breathing rate%'
                   OR LOWER(test_item_name) LIKE '%spontaneous%rate%')
            """
        }
    )
    sbt_rr_rows = extract_rows(sbt_rr_result)
    if sbt_rr_rows and isinstance(sbt_rr_rows[0], dict):
        try:
            sbt_rr = float(sbt_rr_rows[0]["test_result"])
        except (ValueError, TypeError):
            sbt_rr = None

    return {
        "vital_signs": vs_rows,
        "patient_info": patient_rows[0],
        "diagnoses": diag_rows,
        "orders": order_rows,
        "height_from_anesthesia": height_from_anesthesia,
        "measured_vt_ml": measured_vt_ml,
        "sbt_rr": sbt_rr
    }


def calculate_ibw(height_cm: float, gender: str) -> float:
    """Calculate Ideal Body Weight (IBW) in kg."""
    height_inches = height_cm / 2.54
    if gender.lower() in ["male", "m"]:
        ibw = 50 + 2.3 * (height_inches - 60)
    else:
        ibw = 45.5 + 2.3 * (height_inches - 60)
    return max(ibw, 40.0)


def estimate_tidal_volume(ibw_kg: float, is_copd: bool = False) -> float:
    """Estimate tidal volume in mL based on IBW."""
    vt_per_kg = 5.5 if is_copd else 6.5
    return vt_per_kg * ibw_kg


def calculate_rsbi(respiratory_rate: float, tidal_volume_ml: float) -> float:
    """Calculate Rapid Shallow Breathing Index. RSBI = f / Vt (breaths/min / L)"""
    vt_liters = tidal_volume_ml / 1000.0
    return respiratory_rate / vt_liters


def interpret_rsbi(rsbi: float) -> str:
    """Interpret RSBI value for clinical decision-making."""
    if rsbi < 80:
        return "Favorable for weaning - low RSBI suggests adequate respiratory muscle endurance and efficient breathing pattern. Patient likely ready for spontaneous breathing trial and extubation."
    elif rsbi < 105:
        return "Acceptable for weaning - RSBI below the classic threshold of 105. Patient has a reasonable probability of successful extubation. Proceed with spontaneous breathing trial."
    elif rsbi < 130:
        return "Caution - RSBI above 105 suggests increased risk of weaning failure. Patient may have inadequate respiratory reserve. Consider optimizing contributing factors before SBT."
    else:
        return "High risk of weaning failure - RSBI significantly elevated. Rapid shallow breathing pattern indicates respiratory muscle fatigue. Extubation likely to fail; continue ventilatory support."


async def main():
    parser = argparse.ArgumentParser(description="Calculate RSBI for a patient")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--rr", type=float, default=None, help="Respiratory rate in breaths/min (overrides database)")
    parser.add_argument("--vt", type=float, default=None, help="Tidal volume in mL (overrides database/estimation)")
    args = parser.parse_args()

    patient_id = args.patient_id
    override_rr = args.rr
    override_vt = args.vt

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(patient_id, manager)

        # Extract patient demographics
        pi = data["patient_info"]
        gender = pi.get("gender", "Unknown")
        age = pi.get("patient_age", None)

        # Determine if COPD
        diagnoses = [d.get("diagnosis_name", "").lower() for d in data["diagnoses"]]
        is_copd = any("copd" in d or "chronic obstructive" in d for d in diagnoses)

        # Check for mechanical ventilation in orders
        orders = [o.get("order_name", "").lower() for o in data["orders"]]
        on_ventilator = any("ventilat" in o or "intubat" in o for o in orders)
        has_sbt = any("spontaneous breathing trial" in o for o in orders)

        # Get height: vital_signs -> anesthesia_record
        height_cm = None
        for vs in data["vital_signs"]:
            h = vs.get("height")
            if h is not None:
                try:
                    height_cm = float(h)
                    break
                except (ValueError, TypeError):
                    continue

        if height_cm is None:
            height_cm = data.get("height_from_anesthesia")

        # Get measured Vt
        measured_vt_ml = data.get("measured_vt_ml")

        # Get respiratory rate: override > SBT RR > vital signs
        if override_rr is not None:
            respiratory_rate = override_rr
            rr_source = "Command-line override (SBT measurement)"
        else:
            respiratory_rate = data.get("sbt_rr")
            rr_source = "SBT measurement (lab)"

            # Priority 1: Look for SBT-specific breathe entries (preferred for RSBI)
            for vs in data["vital_signs"]:
                b = vs.get("breathe")
                if b is not None and ('sbt' in str(b).lower() or 'spontaneous' in str(b).lower() or 'cpap' in str(b).lower() or 't-piece' in str(b).lower() or 'ps ' in str(b).lower()):
                    rr = parse_breathe_field(b)
                    if rr is not None:
                        respiratory_rate = rr
                        rr_source = f"Vital signs (SBT entry) [from: {b}]"
                        break

            # Priority 2: Use spontaneous/other non-ventilator-set RR if no SBT found
            if respiratory_rate is None:
                for vs in data["vital_signs"]:
                    b = vs.get("breathe")
                    if b is not None:
                        b_str = str(b).lower()
                        # Skip ventilator-set rates - RSBI requires spontaneous breathing
                        if 'ventilator set' in b_str or 'set rate' in b_str:
                            continue
                        rr = parse_breathe_field(b)
                        if rr is not None:
                            if respiratory_rate is None or rr < respiratory_rate:
                                respiratory_rate = rr
                                rr_source = f"Vital signs (spontaneous RR) [from: {b}]"

            # Priority 3: Fall back to any RR including ventilator-set (with warning)
            if respiratory_rate is None:
                for vs in data["vital_signs"]:
                    b = vs.get("breathe")
                    if b is not None:
                        rr = parse_breathe_field(b)
                        if rr is not None:
                            if respiratory_rate is None or rr < respiratory_rate:
                                respiratory_rate = rr
                                rr_source = f"Vital signs (fallback - may include ventilator rate) [from: {b}]"

        if respiratory_rate is None:
            raise ValueError(f"No respiratory rate found for patient {patient_id}")

        # Get weight for fallback Vt estimation
        weight_kg = None
        for vs in data["vital_signs"]:
            w = vs.get("weight")
            if w is not None:
                weight_kg = parse_weight_kg(w)
                if weight_kg is not None:
                    break
        if weight_kg is None and data.get("height_from_anesthesia") is None:
            # Try anesthesia weight
            for row in data.get("vital_signs", []):
                w = row.get("weight")
                if w is not None:
                    weight_kg = parse_weight_kg(w)
                    if weight_kg is not None:
                        break

        # Determine tidal volume: override > measured > estimated
        vt_source = None
        if override_vt is not None:
            tidal_volume_ml = override_vt
            vt_source = "Command-line override (SBT measurement)"
        elif measured_vt_ml is not None:
            tidal_volume_ml = measured_vt_ml
            vt_source = "Measured (ventilator/admission record)"
        elif height_cm is not None:
            ibw = calculate_ibw(height_cm, gender)
            tidal_volume_ml = estimate_tidal_volume(ibw, is_copd)
            vt_source = f"Estimated ({5.5 if is_copd else 6.5} mL/kg IBW={ibw:.1f} kg)"
        elif weight_kg is not None:
            # Fallback: estimate Vt using actual body weight
            vt_per_kg = 5.5 if is_copd else 6.0
            tidal_volume_ml = vt_per_kg * weight_kg
            vt_source = f"Estimated ({vt_per_kg} mL/kg actual BW={weight_kg:.1f} kg, no height available)"
        else:
            raise ValueError(
                f"Cannot calculate RSBI: no measured tidal volume, no height, "
                f"and no weight available for patient {patient_id}"
            )

        tidal_volume_l = tidal_volume_ml / 1000.0

        # Calculate RSBI
        rsbi = calculate_rsbi(respiratory_rate, tidal_volume_ml)

        # Interpret
        interpretation = interpret_rsbi(rsbi)

        # Output results
        print("=" * 60)
        print("RAPID SHALLOW BREATHING INDEX (RSBI) CALCULATION")
        print("=" * 60)
        print()
        print(f"Patient ID:       {patient_id}")
        print(f"Age:              {age} years")
        print(f"Gender:           {gender}")
        print(f"COPD Diagnosis:   {'Yes' if is_copd else 'No'}")
        print(f"On Ventilator:    {'Yes' if on_ventilator else 'No'}")
        print(f"SBT Ordered:      {'Yes' if has_sbt else 'No'}")
        print()
        print("--- Input Parameters ---")
        if height_cm is not None:
            print(f"Height:           {height_cm} cm ({height_cm/2.54:.1f} inches)")
            ibw_display = calculate_ibw(height_cm, gender)
            print(f"Ideal Body Weight:{ibw_display:.1f} kg")
        else:
            print(f"Height:           Not available (using measured VT)")
        print(f"Tidal Volume:     {tidal_volume_ml:.0f} mL ({tidal_volume_l:.3f} L) [{vt_source}]")
        print(f"Respiratory Rate: {respiratory_rate:.0f} breaths/min [{rr_source}]")
        print()
        print("--- RSBI Result ---")
        print(f"RSBI (f/Vt):      {rsbi:.1f} breaths/min/L")
        print()
        print("--- Interpretation ---")
        print(f"{interpretation}")
        print()
        print("--- Threshold Reference ---")
        print(f"  RSBI < 105:  Favorable for weaning (likely SBT success)")
        print(f"  RSBI >= 105: Unfavorable (increased risk of weaning failure)")
        print()
        if override_vt is not None:
            print("Note: Tidal volume provided as clinical measurement during SBT.")
        elif measured_vt_ml is not None:
            print("Note: Tidal volume from measured ventilator data.")
        else:
            print("Note: Tidal volume estimated from ideal body weight.")
            print("      Direct measurement during SBT is preferred when available.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
