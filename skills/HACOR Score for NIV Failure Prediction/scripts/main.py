#!/usr/bin/env python3
"""
HACOR Score for NIV Failure Prediction Calculator

Predicts failure of noninvasive ventilation (NIV) in hypoxemic patients
by assessing Heart rate, Acidosis, Consciousness, Oxygenation, and Respiratory rate.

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


def extract_sql_rows(mcp_result) -> list:
    """Extract rows from the MCP run_read_only_sql result format."""
    if isinstance(mcp_result, str):
        try:
            mcp_result = json.loads(mcp_result)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(mcp_result, list) and len(mcp_result) > 0:
        first_entry = mcp_result[0]
        if isinstance(first_entry, dict) and "result" in first_entry:
            return first_entry["result"]
        return mcp_result

    return []


def extract_numeric(value_str) -> float:
    """Extract the first numeric value from a string like '122 /min' or '86 mmHg'."""
    if value_str is None:
        return None
    match = re.search(r'[\d.]+', str(value_str))
    if match:
        return float(match.group())
    return None


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch vital signs, lab results, NIV orders, and GCS data from EHR."""

    # Query vital signs (heart rate, respiratory rate)
    # Prefer ICU vitals for HACOR assessment (applied 1h after NIV initiation)
    vitals_query = f"""
    SELECT heart_rate, breathe, systolic_pressure, temperature, dept_name, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND heart_rate IS NOT NULL
      AND breathe IS NOT NULL
    ORDER BY
        CASE WHEN dept_name ILIKE '%ICU%' OR dept_name ILIKE '%intensive%' THEN 0 ELSE 1 END,
        measure_time DESC NULLS LAST
    """
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_query}
    )
    vitals_rows = extract_sql_rows(vitals_result)

    # Query lab results (pH, PaO2, FiO2 from ABG)
    labs_query = f"""
    SELECT test_item_name, test_result, sample_name, test_report_name
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_report_name = 'Arterial Blood Gas'
    ORDER BY report_time DESC NULLS LAST
    """
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": labs_query}
    )
    labs_rows = extract_sql_rows(labs_result)

    # Query NIV/CPAP orders for FiO2 from specification field
    niv_query = f"""
    SELECT order_name, specification, usage
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND (order_name ILIKE '%ventilat%'
        OR order_name ILIKE '%NIV%'
        OR order_name ILIKE '%CPAP%'
        OR order_name ILIKE '%BiPAP%'
        OR order_name ILIKE '%noninvasive%'
        OR specification ILIKE '%FiO2%'
        OR specification ILIKE '%fio2%')
    ORDER BY order_begin_time DESC NULLS LAST
    """
    niv_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": niv_query}
    )
    niv_rows = extract_sql_rows(niv_result)

    # Query admission record for GCS value
    gcs_query = f"""
    SELECT physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND (physical_examination ILIKE '%GCS%'
        OR physical_examination ILIKE '%Glasgow%')
    LIMIT 1
    """
    gcs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": gcs_query}
    )
    gcs_rows = extract_sql_rows(gcs_result)

    # Check for confusion / altered mental status
    confusion_query = f"""
    SELECT 'diagnosis' AS source, diagnosis_name AS text
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND (diagnosis_name ILIKE '%confusion%'
        OR diagnosis_name ILIKE '%altered mental%'
        OR diagnosis_name ILIKE '%encephalopathy%'
        OR diagnosis_name ILIKE '%delirium%')
    UNION ALL
    SELECT 'exam' AS source, exam_findings AS text
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_findings ILIKE '%confusion%'
        OR exam_findings ILIKE '%altered mental%'
        OR exam_findings ILIKE '%encephalopathy%'
        OR exam_findings ILIKE '%delirium%'
        OR exam_conclusion ILIKE '%confusion%'
        OR exam_conclusion ILIKE '%altered mental%')
    UNION ALL
    SELECT 'admission' AS source, chief_complaints AS text
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND (chief_complaints ILIKE '%confusion%'
        OR chief_complaints ILIKE '%altered mental%')
    """
    confusion_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": confusion_query}
    )
    confusion_rows = extract_sql_rows(confusion_result)

    return {
        "vitals": vitals_rows,
        "labs": labs_rows,
        "niv_orders": niv_rows,
        "gcs_rows": gcs_rows,
        "confusion_indicators": confusion_rows
    }


def parse_clinical_data(raw_data: dict) -> dict:
    """Parse raw EHR data into structured clinical parameters."""

    parsed = {
        "heart_rate": None,
        "respiratory_rate": None,
        "ph": None,
        "pao2": None,
        "fio2": None,
        "gcs": None
    }

    # Parse vitals - values may include units like '122 /min', '37 /min'
    vitals = raw_data.get("vitals", [])
    if vitals and isinstance(vitals, list) and len(vitals) > 0:
        latest = vitals[0]
        if isinstance(latest, dict):
            if latest.get("heart_rate"):
                val = extract_numeric(latest["heart_rate"])
                if val is not None:
                    parsed["heart_rate"] = int(val)
            if latest.get("breathe"):
                val = extract_numeric(latest["breathe"])
                if val is not None:
                    parsed["respiratory_rate"] = int(val)

    # Parse labs - ABG results
    labs = raw_data.get("labs", [])
    abg_samples = []
    current_sample = {}

    for row in labs:
        if isinstance(row, dict):
            item_name = row.get("test_item_name", "")
            item_name_lower = item_name.lower()
            test_result = row.get("test_result", "")
            try:
                value = float(test_result)
            except (ValueError, TypeError):
                continue

            if "ph" in item_name_lower and "pao2" not in item_name_lower and "po2" not in item_name_lower:
                if current_sample:
                    abg_samples.append(current_sample)
                current_sample = {"ph": value}
            elif "paco2" in item_name_lower or "pco2" in item_name_lower:
                pass
            elif "pao2" in item_name_lower or "po2" in item_name_lower or "partial" in item_name_lower:
                current_sample["pao2"] = value
            elif "fio2" in item_name_lower:
                current_sample["fio2"] = value / 100.0 if value > 1 else value

    if current_sample:
        abg_samples.append(current_sample)

    # Select the ABG sample: prefer the one with the lowest FiO2
    best_sample = None
    for sample in abg_samples:
        if "pao2" in sample and "fio2" in sample and sample["fio2"] > 0:
            if best_sample is None or sample["fio2"] < best_sample["fio2"]:
                best_sample = sample

    if best_sample:
        parsed["pao2"] = best_sample.get("pao2")
        parsed["fio2"] = best_sample.get("fio2")
        if "ph" in best_sample:
            parsed["ph"] = best_sample["ph"]
        else:
            for s in abg_samples:
                if "ph" in s:
                    parsed["ph"] = s["ph"]
                    break
    else:
        # Fallback: use first PaO2/pH found across all samples
        for sample in abg_samples:
            if "pao2" in sample and parsed["pao2"] is None:
                parsed["pao2"] = sample["pao2"]
            if "ph" in sample and parsed["ph"] is None:
                parsed["ph"] = sample["ph"]

    # Parse FiO2 from order_inpatient if not found in ABG
    # NIV/CPAP orders may contain FiO2 in the specification field
    if parsed["fio2"] is None:
        niv_orders = raw_data.get("niv_orders", [])
        for row in niv_orders:
            if isinstance(row, dict):
                spec = row.get("specification", "")
                if spec:
                    fio2_match = re.search(r'FiO2\s*(\d+(?:\.\d+)?)\s*%?', spec, re.IGNORECASE)
                    if fio2_match:
                        fio2_val = float(fio2_match.group(1))
                        parsed["fio2"] = fio2_val / 100.0 if fio2_val > 1 else fio2_val
                        break

    # Parse GCS from admission record physical_examination
    gcs_from_record = None
    gcs_rows = raw_data.get("gcs_rows", [])
    for row in gcs_rows:
        if isinstance(row, dict):
            phys_exam = row.get("physical_examination", "")
            if phys_exam:
                gcs_match = re.search(r'GCS\s*[:=]?\s*(\d{1,2})', phys_exam, re.IGNORECASE)
                if not gcs_match:
                    gcs_match = re.search(r'Glasgow\s+Coma\s+Scale\s*[:=]?\s*(\d{1,2})', phys_exam, re.IGNORECASE)
                if gcs_match:
                    gcs_from_record = int(gcs_match.group(1))
                    break

    if gcs_from_record is not None:
        parsed["gcs"] = gcs_from_record
    else:
        confusion_indicators = raw_data.get("confusion_indicators", [])
        if confusion_indicators and isinstance(confusion_indicators, list) and len(confusion_indicators) > 0:
            parsed["gcs"] = 13
        else:
            parsed["gcs"] = 15

    return parsed


def calculate_hacor(heart_rate: int, ph: float, gcs: int, pao2: float, fio2: float, respiratory_rate: int) -> dict:
    """
    Calculate the HACOR Score for NIV Failure Prediction.

    Parameters:
        heart_rate: Heart rate in beats/min
        ph: Arterial pH
        gcs: Glasgow Coma Scale score
        pao2: Arterial pO2 in mmHg
        fio2: Fraction of inspired oxygen (e.g., 0.60)
        respiratory_rate: Respiratory rate in breaths/min

    Returns:
        Dictionary with HACOR score, component breakdown, and interpretation
    """
    score = 0
    components = {}

    # H - Heart rate
    if heart_rate >= 121:
        hr_points = 1
    else:
        hr_points = 0
    score += hr_points
    components["heart_rate"] = {"value": heart_rate, "points": hr_points}

    # A - Acidosis (pH)
    if ph >= 7.35:
        ph_points = 0
    elif 7.30 <= ph <= 7.34:
        ph_points = 2
    elif 7.25 <= ph <= 7.29:
        ph_points = 3
    elif ph < 7.25:
        ph_points = 4
    else:
        ph_points = 0
    score += ph_points
    components["acidosis_ph"] = {"value": ph, "points": ph_points}

    # C - Consciousness (GCS)
    if gcs == 15:
        gcs_points = 0
    elif 13 <= gcs <= 14:
        gcs_points = 2
    elif 11 <= gcs <= 12:
        gcs_points = 5
    elif gcs <= 10:
        gcs_points = 10
    else:
        gcs_points = 0
    score += gcs_points
    components["consciousness_gcs"] = {"value": gcs, "points": gcs_points}

    # O - Oxygenation (PaO2/FiO2 ratio)
    pf_ratio = pao2 / fio2 if fio2 > 0 else 0

    if pf_ratio >= 201:
        pf_points = 0
    elif 176 <= pf_ratio <= 200:
        pf_points = 2
    elif 151 <= pf_ratio <= 175:
        pf_points = 3
    elif 126 <= pf_ratio <= 150:
        pf_points = 4
    elif 101 <= pf_ratio <= 125:
        pf_points = 5
    elif pf_ratio <= 100:
        pf_points = 6
    else:
        pf_points = 0
    score += pf_points
    components["oxygenation_pf_ratio"] = {"value": round(pf_ratio, 2), "points": pf_points}

    # R - Respiratory rate
    if respiratory_rate <= 30:
        rr_points = 0
    elif 31 <= respiratory_rate <= 35:
        rr_points = 1
    elif 36 <= respiratory_rate <= 40:
        rr_points = 2
    elif 41 <= respiratory_rate <= 45:
        rr_points = 3
    elif respiratory_rate >= 46:
        rr_points = 4
    else:
        rr_points = 0
    score += rr_points
    components["respiratory_rate"] = {"value": respiratory_rate, "points": rr_points}

    # Interpretation
    if score > 5:
        risk_category = "High risk"
        interpretation = "High risk of NIV failure (>80% risk). Early intubation should be strongly considered."
    else:
        risk_category = "Low risk"
        interpretation = "Low risk of NIV failure. Continue NIV with close monitoring."

    return {
        "hacor_score": score,
        "pao2_fio2_ratio": round(pf_ratio, 2),
        "risk_category": risk_category,
        "interpretation": interpretation,
        "components": components
    }


async def main():
    parser = argparse.ArgumentParser(description="HACOR Score for NIV Failure Prediction")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data from EHR
        raw_data = await fetch_patient_data(args.patient_id, manager)

        # Parse clinical data
        clinical_params = parse_clinical_data(raw_data)

        # Validate required parameters
        missing = [k for k, v in clinical_params.items() if v is None]
        if missing:
            print(f"WARNING: Missing parameters: {missing}. Using available data only.")

        # Use defaults for any missing values
        heart_rate = clinical_params["heart_rate"] or 0
        ph = clinical_params["ph"] or 7.40
        gcs = clinical_params["gcs"] or 15
        pao2 = clinical_params["pao2"] or 0
        fio2 = clinical_params["fio2"] or 0.21
        respiratory_rate = clinical_params["respiratory_rate"] or 0

        # Calculate HACOR Score
        result = calculate_hacor(heart_rate, ph, gcs, pao2, fio2, respiratory_rate)

        # Output results
        print("=" * 60)
        print("HACOR Score for NIV Failure Prediction")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print()
        print("Component Breakdown:")
        for component, data in result["components"].items():
            print(f"  {component}: value={data['value']}, points=+{data['points']}")
        print()
        print(f"PaO2/FiO2 Ratio: {result['pao2_fio2_ratio']} mmHg")
        print(f"HACOR Score: {result['hacor_score']}")
        print(f"Risk Category: {result['risk_category']}")
        print(f"Interpretation: {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
