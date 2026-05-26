#!/usr/bin/env python3
"""
HACOR Score Calculator
Predicts failure of noninvasive ventilation (NIV) in hypoxemic patients.
Applied 60 minutes after initiating NIV.
"""

import os
import re
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


def extract_number(text):
    """Extract the first numeric value from a text string."""
    if text is None:
        return None
    match = re.search(r'[\d.]+', str(text))
    if match:
        try:
            return float(match.group())
        except ValueError:
            return None
    return None


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch vital signs and lab results for the patient from EHR."""

    # Query vital signs (heart rate, respiratory rate)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT heart_rate, breathe, pulse, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            AND is_valid = TRUE
            ORDER BY measure_time DESC
            LIMIT 5
            """
        }
    )

    # Query lab results (pH, PaO2, FiO2 from ABG) - use ILIKE to handle qualifiers
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, report_time, sample_name, report_id
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND is_valid = TRUE
            AND (test_item_name ILIKE '%pH%' OR test_item_name ILIKE '%PaO2%'
                 OR test_item_name ILIKE '%pO2%' OR test_item_name ILIKE '%FiO2%'
                 OR test_item_name ILIKE '%pCO2%' OR test_item_name ILIKE '%PCO2%')
            ORDER BY report_time DESC, report_id DESC
            """
        }
    )

    # Query admission_record for FiO2 and GCS if not found in labs
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, physical_examination, accessory_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            AND is_valid = TRUE
            ORDER BY record_time DESC
            LIMIT 1
            """
        }
    )

    return {
        "vitals": vitals_result,
        "labs": labs_result,
        "admission": admission_result
    }


def parse_mcp_result(data) -> list:
    """Parse MCP result: a JSON string like [{"sql_id": 0, "result": [...]}]."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
    return []


def parse_vitals(vitals_data) -> dict:
    """Parse vital signs data to extract heart rate and respiratory rate.
    Handles text values with units (e.g., '128 /min', '34 /min (mechanically ventilated)').
    Prefers records where both HR and RR are present."""
    heart_rate = None
    respiratory_rate = None

    rows = parse_mcp_result(vitals_data)
    if rows:
        # First pass: look for records where both HR and RR are present (spontaneous breathing)
        for row in rows:
            hr_val = extract_number(row.get("heart_rate") or row.get("pulse"))
            rr_val = extract_number(row.get("breathe"))
            rr_text = str(row.get("breathe") or "")
            # Skip mechanically ventilated entries for HACOR (which is for NIV/spontaneous breathing)
            if hr_val and rr_val and "mechanically" not in rr_text.lower():
                heart_rate = int(hr_val)
                respiratory_rate = int(rr_val)
                break

        # Second pass: if still missing, take most recent non-null values
        if heart_rate is None:
            for row in rows:
                hr_val = extract_number(row.get("heart_rate") or row.get("pulse"))
                if hr_val:
                    heart_rate = int(hr_val)
                    break
        if respiratory_rate is None:
            for row in rows:
                rr_val = extract_number(row.get("breathe"))
                if rr_val:
                    respiratory_rate = int(rr_val)
                    break

    return {
        "heart_rate": heart_rate,
        "respiratory_rate": respiratory_rate
    }


def parse_labs(labs_data) -> dict:
    """Parse lab results to extract pH, PaO2, and FiO2.
    Uses ILIKE matching to handle qualifiers like 'PaO2 (arterial)', 'pH (arterial)'."""
    ph = None
    pao2 = None
    fio2 = None
    paco2 = None

    rows = parse_mcp_result(labs_data)
    if rows:
        for row in rows:
            item_name = row.get("test_item_name", "")
            try:
                value = float(row["test_result"])
            except (ValueError, TypeError):
                continue

            if "ph" in item_name.lower() and ph is None:
                ph = value
            elif ("pao2" in item_name.lower() or "po2" in item_name.lower()) and pao2 is None:
                pao2 = value
            elif "fio2" in item_name.lower() and fio2 is None:
                # FiO2 may be stored as percentage (80) or decimal (0.80)
                if value > 1:
                    fio2 = value / 100.0
                else:
                    fio2 = value
            elif ("pco2" in item_name.lower() or "pco2" in item_name.lower()) and paco2 is None:
                paco2 = value

    return {
        "ph": ph,
        "pao2": pao2,
        "fio2": fio2,
        "paco2": paco2
    }


def parse_admission_for_fio2(admission_data) -> dict:
    """Parse admission record to extract FiO2 from clinical text."""
    fio2 = None
    gcs = None

    rows = parse_mcp_result(admission_data)
    if rows:
        for row in rows:
            for field in ["document_content", "physical_examination", "accessory_examination"]:
                text = str(row.get(field, ""))
                if not text:
                    continue

                # Search for FiO2 pattern (e.g., "FiO2 0.90", "FIO2 90%", "FiO2 of 0.6")
                if fio2 is None:
                    fio2_match = re.search(r'FiO2\s+(?:of\s+)?([\d.]+)', text, re.IGNORECASE)
                    if fio2_match:
                        raw_val = fio2_match.group(1).rstrip('.')
                        val = float(raw_val)
                        if val > 1:
                            fio2 = val / 100.0
                        else:
                            fio2 = val

                # Search for GCS (e.g., "GCS 15", "Glasgow Coma Scale 15")
                if gcs is None:
                    gcs_match = re.search(r'GCS\s+(\d+)', text, re.IGNORECASE)
                    if gcs_match:
                        gcs = int(gcs_match.group(1))

                # Infer GCS from clinical descriptions if no explicit GCS found
                if gcs is None:
                    text_lower = text.lower()
                    # "follows simple commands" + "confused" → typically GCS 13-14 (E4V4M6=14 or E3V4M6=13)
                    if 'follows commands' in text_lower or 'follows simple commands' in text_lower:
                        if 'confused' in text_lower or 'disoriented' in text_lower:
                            gcs = 13  # Confused but follows commands
                        else:
                            gcs = 14  # Oriented, follows commands
                    elif 'lethargic' in text_lower or 'drowsy' in text_lower:
                        gcs = 12
                    elif 'stuporous' in text_lower or 'arousable' in text_lower:
                        gcs = 8
                    elif 'comatose' in text_lower or 'unresponsive' in text_lower:
                        gcs = 3

    return {"fio2": fio2, "gcs": gcs}


def calculate_hacor(heart_rate: int, ph: float, gcs: int, pao2: float, fio2: float, respiratory_rate: int) -> dict:
    """
    Calculate the HACOR Score.

    Parameters:
        heart_rate: Heart rate in beats/min
        ph: Arterial pH
        gcs: Glasgow Coma Scale score
        pao2: PaO2 in mm Hg
        fio2: FiO2 as decimal (e.g., 0.80)
        respiratory_rate: Respiratory rate in breaths/min

    Returns:
        Dictionary with score components, total score, and risk category
    """
    score = 0
    components = {}

    # Heart rate
    if heart_rate <= 120:
        hr_points = 0
    else:  # >= 121
        hr_points = 1
    score += hr_points
    components["heart_rate"] = {"value": heart_rate, "points": hr_points}

    # Acidosis (pH)
    if ph >= 7.35:
        ph_points = 0
    elif 7.30 <= ph <= 7.34:
        ph_points = 2
    elif 7.25 <= ph <= 7.29:
        ph_points = 3
    else:  # < 7.25
        ph_points = 4
    score += ph_points
    components["ph"] = {"value": ph, "points": ph_points}

    # Consciousness (GCS)
    if gcs == 15:
        gcs_points = 0
    elif 13 <= gcs <= 14:
        gcs_points = 2
    elif 11 <= gcs <= 12:
        gcs_points = 5
    else:  # <= 10
        gcs_points = 10
    score += gcs_points
    components["gcs"] = {"value": gcs, "points": gcs_points}

    # Oxygenation (PaO2/FiO2)
    pao2_fio2 = pao2 / fio2 if fio2 > 0 else 0
    if pao2_fio2 >= 201:
        pf_points = 0
    elif 176 <= pao2_fio2 <= 200:
        pf_points = 2
    elif 151 <= pao2_fio2 <= 175:
        pf_points = 3
    elif 126 <= pao2_fio2 <= 150:
        pf_points = 4
    elif 101 <= pao2_fio2 <= 125:
        pf_points = 5
    else:  # <= 100
        pf_points = 6
    score += pf_points
    components["pao2_fio2"] = {"value": round(pao2_fio2, 2), "points": pf_points}

    # Respiratory rate
    if respiratory_rate <= 30:
        rr_points = 0
    elif 31 <= respiratory_rate <= 35:
        rr_points = 1
    elif 36 <= respiratory_rate <= 40:
        rr_points = 2
    elif 41 <= respiratory_rate <= 45:
        rr_points = 3
    else:  # >= 46
        rr_points = 4
    score += rr_points
    components["respiratory_rate"] = {"value": respiratory_rate, "points": rr_points}

    # Risk category
    if score <= 5:
        risk_category = "Low risk"
    else:
        risk_category = "High risk"

    return {
        "components": components,
        "hacor_score": score,
        "risk_category": risk_category,
        "pao2_fio2_ratio": round(pao2_fio2, 2)
    }


async def main(patient_id: str):
    """Main function to compute HACOR Score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(patient_id, manager)

        # Parse vitals
        vitals = parse_vitals(data.get("vitals"))
        heart_rate = vitals["heart_rate"]
        respiratory_rate = vitals["respiratory_rate"]

        # Parse labs
        labs = parse_labs(data.get("labs"))
        ph = labs["ph"]
        pao2 = labs["pao2"]
        fio2 = labs["fio2"]

        # Parse admission record for FiO2 and GCS if not in labs
        admission = parse_admission_for_fio2(data.get("admission"))
        if fio2 is None:
            fio2 = admission["fio2"]
        gcs = admission.get("gcs") or 15  # Default to 15 (normal) if not documented

        # Validate required inputs
        missing = []
        if heart_rate is None:
            missing.append("Heart rate")
        if respiratory_rate is None:
            missing.append("Respiratory rate")
        if ph is None:
            missing.append("pH")
        if pao2 is None:
            missing.append("PaO2")
        if fio2 is None:
            missing.append("FiO2")

        if missing:
            print(f"ERROR: Missing required data: {', '.join(missing)}")
            print("Cannot calculate HACOR Score without all required inputs.")
            return

        # Calculate HACOR Score
        result = calculate_hacor(heart_rate, ph, gcs, pao2, fio2, respiratory_rate)

        # Output results
        print("=" * 60)
        print("HACOR Score - NIV Failure Risk Assessment")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Input Parameters:")
        print(f"  Heart Rate:        {heart_rate} bpm")
        print(f"  pH (arterial):     {ph}")
        print(f"  GCS:               {gcs} (assumed normal if not documented)")
        print(f"  PaO2:              {pao2} mm Hg")
        print(f"  FiO2:              {fio2}")
        print(f"  PaO2/FiO2 Ratio:   {result['pao2_fio2_ratio']} mm Hg")
        print(f"  Respiratory Rate:  {respiratory_rate} breaths/min")
        print()
        print("Score Components:")
        for component, info in result["components"].items():
            print(f"  {component:20s}: value={info['value']}, points=+{info['points']}")
        print()
        print(f"HACOR Score: {result['hacor_score']}")
        print(f"Risk Category: {result['risk_category']}")
        print()
        if result["hacor_score"] > 5:
            print("INTERPRETATION: High risk of NIV failure (>80% risk).")
            print("RECOMMENDATION: Consider early intubation to reduce in-hospital mortality.")
        else:
            print("INTERPRETATION: Low risk of NIV failure.")
            print("RECOMMENDATION: Continue NIV with close monitoring and frequent reassessment.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate HACOR Score for NIV failure prediction")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
