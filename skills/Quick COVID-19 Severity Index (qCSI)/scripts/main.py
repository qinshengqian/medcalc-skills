#!/usr/bin/env python3
"""
Quick COVID-19 Severity Index (qCSI) Calculator

Predicts 24-hour risk of critical respiratory illness in patients
admitted from the ED with COVID-19.

Scoring:
  Respiratory Rate (breaths/min):
    ≤22  -> 0 points
    23-28 -> +1 point
    >28   -> +2 points

  Pulse Oximetry (lowest SpO2 in first 4 hours, %):
    >92%   -> 0 points
    89-92% -> +2 points
    ≤88%   -> +5 points

  Oxygen Flow Rate (L/min):
    ≤2   -> 0 points
    3-4  -> +4 points
    5-6  -> +5 points
    >6 / high-flow -> +5 points

  Interpretation:
    Score ≤3: Low risk (~4% risk of critical illness at 24 hrs)
    Score >3: High risk (significantly elevated risk)
"""

import os
import sys
import json
import re
import argparse
import asyncio
from mymcp.manager import MCPManager


def extract_spo2_from_text(text: str) -> int:
    """Extract SpO2 value from clinical text using pattern matching."""
    if not text:
        return None
    patterns = [
        r'[Ss][Pp][Oo]2\s*(?:was|is|of|=)?\s*(\d{1,3})\s*%?',
        r'[Oo]xygen\s+saturation\s*(?:was|is|of|=)?\s*(\d{1,3})\s*%?',
        r'[Ss]at\s*(?:was|is|of|=)?\s*(\d{1,3})\s*%?',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, text)
        if matches:
            values = [int(m) for m in matches if 50 <= int(m) <= 100]
            if values:
                return min(values)  # Return lowest SpO2
    return None


def extract_o2_flow_from_text(text: str) -> int:
    """Extract oxygen flow rate from clinical text."""
    if not text:
        return None
    patterns = [
        r'(\d+)\s*L/min',
        r'flow\s*(\d+)',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            return max(int(m) for m in matches)
    return None


def extract_rr_from_text(text: str) -> int:
    """Extract respiratory rate from clinical text."""
    if not text:
        return None
    patterns = [
        r'(?:RR|respiratory\s+rate)\s*(?:was|is|of|=|:)\s*(\d+)',
        r'(\d+)\s*/min',
        r'(\d+)\s*bpm',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            values = [int(m) for m in matches if 6 <= int(m) <= 60]
            if values:
                return max(values)  # Return highest RR encountered
    return None


def calculate_qcsi(respiratory_rate: int, spo2: int, o2_flow_rate: int) -> dict:
    """Calculate the Quick COVID-19 Severity Index."""
    # Respiratory rate scoring
    if respiratory_rate > 28:
        rr_points = 2
    elif 23 <= respiratory_rate <= 28:
        rr_points = 1
    else:
        rr_points = 0

    # SpO2 scoring
    if spo2 <= 88:
        spo2_points = 5
    elif 89 <= spo2 <= 92:
        spo2_points = 2
    else:
        spo2_points = 0

    # O2 flow rate scoring
    if o2_flow_rate >= 5:
        o2_points = 5
    elif 3 <= o2_flow_rate <= 4:
        o2_points = 4
    else:
        o2_points = 0

    total_score = rr_points + spo2_points + o2_points

    if total_score <= 3:
        risk_category = "Low"
        risk_description = "~4% risk of critical illness at 24 hrs"
    else:
        risk_category = "High"
        risk_description = "Significantly elevated risk of critical respiratory illness at 24 hrs"

    return {
        "respiratory_rate": respiratory_rate,
        "respiratory_rate_points": rr_points,
        "spo2": spo2,
        "spo2_points": spo2_points,
        "o2_flow_rate": o2_flow_rate,
        "o2_flow_rate_points": o2_points,
        "qcsi_score": total_score,
        "risk_category": risk_category,
        "risk_description": risk_description,
    }


def parse_mcp_result(raw_result):
    """Parse MCP SQL query result into a list of row dicts."""
    data = raw_result
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []
    # Handle format: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        item = data[0]
        if isinstance(item, dict) and "result" in item:
            result_val = item["result"]
            if isinstance(result_val, str):
                # Could be a string message like "No results returned"
                if not result_val.startswith("["):
                    return []
                try:
                    result_val = json.loads(result_val)
                except json.JSONDecodeError:
                    return []
            if isinstance(result_val, list):
                return result_val
            return []
    # Handle format: {"result": [...]}
    if isinstance(data, dict) and "result" in data:
        result_val = data["result"]
        if isinstance(result_val, str):
            if not result_val.startswith("["):
                return []
            try:
                result_val = json.loads(result_val)
            except json.JSONDecodeError:
                return []
        if isinstance(result_val, list):
            return result_val
        return []
    return []


async def main_async(patient_id: str):
    """Main async function to fetch data and compute qCSI."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Step 1: Get respiratory rate from vital_signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT breathe, measure_time
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time ASC
                LIMIT 1
            """
        }
    )
    vs_rows = parse_mcp_result(vs_result)
    respiratory_rate = None
    if vs_rows and len(vs_rows) > 0:
        rr_str = vs_rows[0].get("breathe")
        if rr_str:
            # Extract numeric value from strings like '34 breaths/min' or '34/min'
            rr_match = re.search(r'(\d+)', str(rr_str))
            if rr_match:
                try:
                    respiratory_rate = int(rr_match.group(1))
                except (ValueError, TypeError):
                    pass

    # Step 2: Get SpO2 and oxygen flow from admission_record
    ar_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT present_illness, document_content, physical_examination
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY record_time DESC
                LIMIT 1
            """
        }
    )
    ar_rows = parse_mcp_result(ar_result)
    spo2 = None
    o2_flow_rate_ar = None
    if ar_rows and len(ar_rows) > 0:
        for field in ["present_illness", "document_content", "physical_examination"]:
            text = ar_rows[0].get(field, "") or ""
            if spo2 is None:
                spo2 = extract_spo2_from_text(text)
            if o2_flow_rate_ar is None:
                o2_flow_rate_ar = extract_o2_flow_from_text(text)

    # Step 3: Get oxygen flow rate from order_inpatient
    o2_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT order_name, once_dose, dose_unit, specification, order_type
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (order_type ILIKE '%oxygen%' OR order_type ILIKE '%respiratory%'
                       OR order_name ILIKE '%oxygen%' OR order_name ILIKE '%nasal%'
                       OR order_name ILIKE '%high-flow%' OR order_name ILIKE '%HFNC%')
                ORDER BY submit_time ASC
            """
        }
    )
    o2_rows = parse_mcp_result(o2_result)
    o2_flow_rate = None
    if o2_rows:
        for row in o2_rows:
            # Check for explicit flow rate in once_dose
            dose = row.get("once_dose")
            dose_unit = row.get("dose_unit") or ""
            spec = row.get("specification") or ""
            order_name = row.get("order_name") or ""

            # If dose_unit is L/min, use once_dose
            if "l/min" in dose_unit.lower() and dose is not None:
                try:
                    flow = int(float(dose))
                    if o2_flow_rate is None or flow > o2_flow_rate:
                        o2_flow_rate = flow
                except (ValueError, TypeError):
                    pass

            # If high-flow nasal cannula, treat as high-flow (assign 50 L/min for scoring)
            if "high-flow" in order_name.lower() or "hfn" in order_name.lower():
                flow_from_spec = extract_o2_flow_from_text(spec)
                if flow_from_spec is not None:
                    if o2_flow_rate is None or flow_from_spec > o2_flow_rate:
                        o2_flow_rate = flow_from_spec
                else:
                    # High-flow device without explicit rate; assign max scoring tier
                    if o2_flow_rate is None or o2_flow_rate < 50:
                        o2_flow_rate = 50

            # Extract from specification field
            if o2_flow_rate is None:
                flow_from_spec = extract_o2_flow_from_text(spec)
                if flow_from_spec is not None:
                    o2_flow_rate = flow_from_spec

    # Prefer admission record text for O2 flow (reflects triage/initial values)
    # Only fall back to order data if admission record has no O2 flow info
    if o2_flow_rate_ar is not None:
        o2_flow_rate = o2_flow_rate_ar
    # If admission record text doesn't have O2 flow, use earliest order
    elif o2_flow_rate is None and o2_rows:
        # Use first (earliest) order's flow rate
        for row in o2_rows:
            dose = row.get("once_dose")
            dose_unit = row.get("dose_unit") or ""
            spec = row.get("specification") or ""
            order_name = row.get("order_name") or ""

            if "l/min" in dose_unit.lower() and dose is not None:
                try:
                    o2_flow_rate = int(float(dose))
                    break
                except (ValueError, TypeError):
                    pass

            if "high-flow" in order_name.lower() or "hfn" in order_name.lower():
                flow_from_spec = extract_o2_flow_from_text(spec)
                if flow_from_spec is not None:
                    o2_flow_rate = flow_from_spec
                else:
                    o2_flow_rate = 50
                break

            flow_from_spec = extract_o2_flow_from_text(spec)
            if flow_from_spec is not None:
                o2_flow_rate = flow_from_spec
                break

    # Also try to extract RR from admission record if not in vital_signs
    if respiratory_rate is None and ar_rows and len(ar_rows) > 0:
        for field in ["present_illness", "physical_examination"]:
            text = ar_rows[0].get(field, "") or ""
            if respiratory_rate is None:
                respiratory_rate = extract_rr_from_text(text)

    # Validate we have all required inputs
    missing = []
    if respiratory_rate is None:
        missing.append("respiratory_rate")
    if spo2 is None:
        missing.append("spo2")
    if o2_flow_rate is None:
        missing.append("o2_flow_rate")

    if missing:
        print(f"ERROR: Could not retrieve the following required parameters: {', '.join(missing)}")
        print("Cannot compute qCSI score.")
        await manager.cleanup()
        return

    # Calculate qCSI
    result = calculate_qcsi(respiratory_rate, spo2, o2_flow_rate)

    # Output results
    print("=" * 60)
    print("Quick COVID-19 Severity Index (qCSI) Results")
    print("=" * 60)
    print(f"Patient ID:              {patient_id}")
    print(f"Respiratory Rate:        {result['respiratory_rate']} breaths/min -> {result['respiratory_rate_points']} points")
    print(f"SpO2 (lowest in 4 hrs):  {result['spo2']}% -> {result['spo2_points']} points")
    print(f"O2 Flow Rate:            {result['o2_flow_rate']} L/min -> {result['o2_flow_rate_points']} points")
    print("-" * 60)
    print(f"qCSI Total Score:        {result['qcsi_score']}")
    print(f"Risk Category:           {result['risk_category']}")
    print(f"Risk Description:        {result['risk_description']}")
    print("=" * 60)

    if result['qcsi_score'] <= 3:
        print("RECOMMENDATION: Low likelihood of critical respiratory illness.")
        print("  Consider ward-level monitoring with serial reassessment.")
    else:
        print("RECOMMENDATION: High likelihood of respiratory deterioration.")
        print("  Consider ICU admission, close monitoring, and early escalation.")
    print("=" * 60)

    await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Quick COVID-19 Severity Index (qCSI) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate qCSI for"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
