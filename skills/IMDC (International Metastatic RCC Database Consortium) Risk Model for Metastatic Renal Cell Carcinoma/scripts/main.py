import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_rows(raw_result):
    """Parse MCP SQL query result into a list of row dicts."""
    # The MCP executor returns a list like [{"sql_id": 0, "result": [...]}]
    # or the inner result may be a JSON string of rows
    if raw_result is None:
        return []

    payload = raw_result
    # If it's a string, try to parse as JSON
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return []

    # Handle list wrapper [{"sql_id": 0, "result": ...}]
    if isinstance(payload, list) and len(payload) > 0:
        inner = payload[0]
        if isinstance(inner, dict) and "result" in inner:
            rows_raw = inner["result"]
            if isinstance(rows_raw, str):
                try:
                    rows_raw = json.loads(rows_raw)
                except json.JSONDecodeError:
                    return []
            return rows_raw if isinstance(rows_raw, list) else []
        elif isinstance(inner, dict):
            return [inner]
        elif isinstance(inner, list):
            return inner

    # Handle dict with "result" key directly
    if isinstance(payload, dict) and "result" in payload:
        rows_raw = payload["result"]
        if isinstance(rows_raw, str):
            try:
                rows_raw = json.loads(rows_raw)
            except json.JSONDecodeError:
                return []
        return rows_raw if isinstance(rows_raw, list) else []

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for all IMDC-relevant patient data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results
    lab_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC NULLS LAST
    """
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Parse lab results
    lab_data = {}
    lab_rows = parse_mcp_rows(lab_result)
    for row in lab_rows:
        item_name = row.get("test_item_name", "")
        if item_name.strip() == "Hemoglobin" or ("Hemoglobin" in item_name and "A1c" not in item_name and "glycated" not in item_name.lower() and "glycosylated" not in item_name.lower()):
            lab_data["hemoglobin"] = float(row["test_result"])
            lab_data["hemoglobin_lln"] = row.get("normal_low")
            lab_data["hemoglobin_uln"] = row.get("normal_high")
        elif "neutrophil" in item_name.lower():
            lab_data["neutrophils"] = float(row["test_result"])
            lab_data["neutrophils_uln"] = row.get("normal_high")
        elif "Platelet" in item_name:
            lab_data["platelets"] = float(row["test_result"])
            lab_data["platelets_uln"] = row.get("normal_high")
        elif "Calcium, corrected" in item_name or "Corrected Calcium" in item_name or "Calcium (corrected)" in item_name or "albumin-corrected" in item_name.lower() or ("calcium" in item_name.lower() and "corrected" in item_name.lower()):
            lab_data["corrected_calcium"] = float(row["test_result"])
            lab_data["corrected_calcium_uln"] = row.get("normal_high")
        elif item_name.strip() == "Calcium" and "corrected_calcium" not in lab_data:
            # Fallback: use total Calcium if no corrected calcium found yet
            lab_data["corrected_calcium"] = float(row["test_result"])
            lab_data["corrected_calcium_uln"] = row.get("normal_high")
        elif item_name.strip() == "Calcium" and "corrected_calcium" not in lab_data:
            # Fallback: plain "Calcium" entry often represents corrected calcium in EHR
            lab_data["corrected_calcium"] = float(row["test_result"])
            lab_data["corrected_calcium_uln"] = row.get("normal_high")
        elif "LDH" in item_name or "Lactate Dehydrogenase" in item_name:
            lab_data["ldh"] = float(row["test_result"])
            lab_data["ldh_uln"] = row.get("normal_high")

    # Query admission record for performance status and clinical context
    admit_query = f"""
    SELECT present_illness, physical_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    LIMIT 1
    """
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )

    admit_data = {}
    admit_rows = parse_mcp_rows(admit_result)
    if admit_rows:
        admit_data = admit_rows[0]

    # Query diagnostic record for time from diagnosis
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_time
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time ASC NULLS LAST
    LIMIT 10
    """
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    diag_data = {}
    diag_rows = parse_mcp_rows(diag_result)
    if diag_rows:
        diag_data = diag_rows[0]

    await manager.cleanup()

    return {
        "lab": lab_data,
        "admission": admit_data,
        "diagnosis": diag_data
    }


def calculate_imdc(data: dict, time_from_diagnosis_months: float = None, karnofsky_ps: int = None, ecog_ps: int = None) -> dict:
    """
    Calculate IMDC risk score for metastatic RCC.

    IMDC Factors (1 point each):
    1. Karnofsky Performance Status < 80% (or ECOG >= 2)
    2. Time from diagnosis to treatment < 1 year
    3. Hemoglobin below LLN
    4. Corrected calcium above ULN
    5. Neutrophils above ULN
    6. Platelets above ULN

    Risk Categories:
    - Favorable: 0 risk factors
    - Intermediate: 1-2 risk factors
    - Poor: 3-6 risk factors
    """
    lab = data.get("lab", {})
    risk_factors = []
    risk_factor_details = []

    # 1. Karnofsky Performance Status < 80% (or ECOG >= 2)
    kps_below_80 = False
    if karnofsky_ps is not None:
        kps_below_80 = karnofsky_ps < 80
    elif ecog_ps is not None:
        kps_below_80 = ecog_ps >= 2
    else:
        # Try to infer from clinical notes
        exam = data.get("admission", {}).get("physical_examination", "")
        pi = data.get("admission", {}).get("present_illness", "")
        combined = (exam + " " + pi).lower()
        if combined:
            if "bedbound" in combined or "wheelchair" in combined or "non-ambulatory" in combined:
                kps_below_80 = True
            elif "fully ambulatory" in combined or "ambulatory" in combined:
                # Fully ambulatory typically corresponds to ECOG 0-1 / KPS 80-100
                kps_below_80 = False
            elif "pain limitation" in combined or "limited ambulation" in combined:
                kps_below_80 = True
    if kps_below_80:
        risk_factors.append("Karnofsky PS < 80%")
    risk_factor_details.append({
        "factor": "Karnofsky Performance Status < 80%",
        "present": kps_below_80,
        "detail": f"KPS={'<80' if kps_below_80 else '>=80'} (inferred from clinical assessment)" if karnofsky_ps is None else f"KPS={karnofsky_ps}"
    })

    # 2. Time from diagnosis to treatment < 1 year
    time_less_than_1yr = False
    inferred_months = None
    if time_from_diagnosis_months is not None:
        time_less_than_1yr = time_from_diagnosis_months < 12
    else:
        # Try to infer from clinical notes
        pi = data.get("admission", {}).get("present_illness", "")
        if pi:
            # Look for patterns like "X months post-diagnosis" or "X months post nephrectomy"
            # Match number before "months" to extract time from diagnosis
            import re
            # Pattern: number followed by "months" with context like "post-diagnosis", "post nephrectomy", etc.
            month_patterns = [
                r'(\d+)\s*months?\s*post[- ]?(?:diagnosis|nephrectomy|op|surgery)',
                r'post[- ]?(?:diagnosis|nephrectomy|op|surgery)[^\d]*(\d+)\s*months?',
                r'(\d+)\s*months?\s*(?:after|following|from|post)',
                r'(?:after|following|from)\s*(?:diagnosis|nephrectomy)\s*[^\d]*(\d+)\s*months?',
            ]
            for pattern in month_patterns:
                match = re.search(pattern, pi.lower())
                if match:
                    inferred_months = int(match.group(1))
                    break
            
            if inferred_months is not None:
                time_less_than_1yr = inferred_months < 12
            # If we cannot determine from notes, leave as False (unknown = no adverse factor)
    if time_less_than_1yr:
        risk_factors.append("Time from diagnosis < 1 year")
    if time_from_diagnosis_months is not None:
        time_detail = f"{time_from_diagnosis_months} months"
    elif inferred_months is not None:
        time_detail = f"inferred from clinical notes (~{inferred_months} months)"
    else:
        time_detail = "Could not determine from clinical notes"
    risk_factor_details.append({
        "factor": "Time from diagnosis to treatment < 1 year",
        "present": time_less_than_1yr,
        "detail": time_detail
    })

    # 3. Hemoglobin below LLN
    hgb_below_lln = False
    hgb = lab.get("hemoglobin")
    hgb_lln = lab.get("hemoglobin_lln")
    if hgb is not None and hgb_lln is not None:
        hgb_below_lln = hgb < hgb_lln
    if hgb_below_lln:
        risk_factors.append("Hemoglobin below LLN")
    risk_factor_details.append({
        "factor": "Hemoglobin below LLN",
        "present": hgb_below_lln,
        "detail": f"Hgb={hgb} g/dL, LLN={hgb_lln} g/dL" if hgb is not None else "Data not available"
    })

    # 4. Corrected calcium above ULN
    ca_above_uln = False
    ca = lab.get("corrected_calcium")
    ca_uln = lab.get("corrected_calcium_uln")
    if ca is not None and ca_uln is not None:
        ca_above_uln = ca > ca_uln
    if ca_above_uln:
        risk_factors.append("Corrected calcium above ULN")
    risk_factor_details.append({
        "factor": "Corrected calcium above ULN",
        "present": ca_above_uln,
        "detail": f"Ca={ca} mg/dL, ULN={ca_uln} mg/dL" if ca is not None else "Data not available"
    })

    # 5. Neutrophils above ULN
    neu_above_uln = False
    neu = lab.get("neutrophils")
    neu_uln = lab.get("neutrophils_uln")
    if neu is not None and neu_uln is not None:
        neu_above_uln = neu > neu_uln
    if neu_above_uln:
        risk_factors.append("Neutrophils above ULN")
    risk_factor_details.append({
        "factor": "Neutrophils above ULN",
        "present": neu_above_uln,
        "detail": f"ANC={neu} x10^9/L, ULN={neu_uln} x10^9/L" if neu is not None else "Data not available"
    })

    # 6. Platelets above ULN
    plt_above_uln = False
    plt = lab.get("platelets")
    plt_uln = lab.get("platelets_uln")
    if plt is not None and plt_uln is not None:
        plt_above_uln = plt > plt_uln
    if plt_above_uln:
        risk_factors.append("Platelets above ULN")
    risk_factor_details.append({
        "factor": "Platelets above ULN",
        "present": plt_above_uln,
        "detail": f"Plt={plt} x10^3/uL, ULN={plt_uln} x10^3/uL" if plt is not None else "Data not available"
    })

    # Determine risk category
    score = len(risk_factors)
    if score == 0:
        category = "Favorable"
        median_os = "~43 months"
    elif score <= 2:
        category = "Intermediate"
        median_os = "~22 months"
    else:
        category = "Poor"
        median_os = "~8 months"

    return {
        "risk_factors_count": score,
        "risk_category": category,
        "median_overall_survival": median_os,
        "risk_factors_present": risk_factors,
        "risk_factor_details": risk_factor_details
    }


async def main():
    parser = argparse.ArgumentParser(description="IMDC Risk Model for Metastatic RCC")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--time_from_diagnosis_months", type=float, default=None,
                        help="Time from diagnosis to treatment in months")
    parser.add_argument("--karnofsky_ps", type=int, default=None,
                        help="Karnofsky Performance Status (0-100)")
    parser.add_argument("--ecog_ps", type=int, default=None,
                        help="ECOG Performance Status (0-5)")
    args = parser.parse_args()

    # Get patient data from EHR
    data = await get_patient_data(args.patient_id)

    # Calculate IMDC score
    result = calculate_imdc(
        data,
        time_from_diagnosis_months=args.time_from_diagnosis_months,
        karnofsky_ps=args.karnofsky_ps,
        ecog_ps=args.ecog_ps
    )

    # Print results
    print("=" * 70)
    print("IMDC (International Metastatic RCC Database Consortium) Risk Model")
    print("=" * 70)
    print(f"Patient ID: {args.patient_id}")
    print()
    print("Risk Factor Assessment:")
    print("-" * 70)
    for detail in result["risk_factor_details"]:
        status = "YES (1 pt)" if detail["present"] else "NO (0 pt)"
        print(f"  {detail['factor']}: {status}")
        print(f"    Detail: {detail['detail']}")
    print()
    print("Results:")
    print("-" * 70)
    print(f"  Number of risk factors: {result['risk_factors_count']}")
    print(f"  Risk factors present: {', '.join(result['risk_factors_present']) if result['risk_factors_present'] else 'None'}")
    print(f"  IMDC Risk Category: {result['risk_category']}")
    print(f"  Median Overall Survival: {result['median_overall_survival']}")
    print()
    print("Interpretation:")
    print("-" * 70)
    if result["risk_category"] == "Favorable":
        print("  Favorable risk (0 factors): Longest expected survival. Single-agent")
        print("  VEGF inhibitors or combination immunotherapy may be appropriate.")
    elif result["risk_category"] == "Intermediate":
        print("  Intermediate risk (1-2 factors): Most common category. Combination")
        print("  immunotherapy (nivolumab + ipilimumab or pembrolizumab + axitinib)")
        print("  is preferred based on CheckMate 214 and KEYNOTE-426 trials.")
    else:
        print("  Poor risk (3+ factors): Worst prognosis. Aggressive systemic therapy")
        print("  warranted. Nivolumab + ipilimumab has shown particular benefit in")
        print("  this subgroup (CheckMate 214).")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
