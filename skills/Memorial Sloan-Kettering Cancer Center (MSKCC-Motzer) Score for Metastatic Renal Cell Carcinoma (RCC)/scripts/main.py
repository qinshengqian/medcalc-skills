#!/usr/bin/env python3
"""
MSKCC/Motzer Score for Metastatic Renal Cell Carcinoma (RCC)

Calculates the Memorial Sloan-Kettering Cancer Center (MSKCC) prognostic score
for patients with metastatic renal cell carcinoma based on 5 criteria:
1. Karnofsky Performance Status < 80%
2. Time from diagnosis to systemic therapy < 1 year
3. Hemoglobin below lower limit of normal (LLN)
4. Corrected calcium above upper limit of normal (ULN)
5. LDH > 1.5 x upper limit of normal (ULN)
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


def parse_mcp_rows(raw_result):
    """Parse MCP SQL query result into a list of row dicts."""
    if raw_result is None:
        return []

    payload = raw_result
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return []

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
    """Retrieve all necessary patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results for hemoglobin, calcium, and LDH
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
        item_lower = item_name.lower()

        if item_name.strip() == "Hemoglobin" or ("Hemoglobin" in item_name and "A1c" not in item_name and "glycated" not in item_lower and "glycosylated" not in item_lower):
            lab_data["hemoglobin"] = float(row["test_result"])
            lab_data["hemoglobin_lln"] = row.get("normal_low")
        elif "Calcium, corrected" in item_name or "Corrected Calcium" in item_name or "Calcium (corrected)" in item_name or "albumin-corrected" in item_lower or ("calcium" in item_lower and "corrected" in item_lower):
            lab_data["corrected_calcium"] = float(row["test_result"])
            lab_data["corrected_calcium_uln"] = row.get("normal_high")
        elif (item_name.strip() == "Calcium" or item_name.strip() == "Calcium, total") and "corrected_calcium" not in lab_data:
            lab_data["corrected_calcium"] = float(row["test_result"])
            lab_data["corrected_calcium_uln"] = row.get("normal_high")
        elif "LDH" in item_name or "Lactate Dehydrogenase" in item_name:
            lab_data["ldh"] = float(row["test_result"])
            lab_data["ldh_uln"] = row.get("normal_high")

    # Query admission records for clinical information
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

    # Query diagnostic records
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


def calculate_mskcc(data: dict, karnofsky_ps: int = None, time_from_diagnosis_months: float = None) -> dict:
    """
    Calculate the MSKCC/Motzer Score based on patient data.

    Five adverse prognostic factors:
    1. KPS < 80%
    2. Time from diagnosis to systemic therapy < 1 year
    3. Hemoglobin < LLN
    4. Corrected calcium > ULN
    5. LDH > 1.5 x ULN

    Risk Categories:
    - Favorable: 0 risk factors
    - Intermediate: 1-2 risk factors
    - Poor: 3-5 risk factors
    """
    lab = data.get("lab", {})
    risk_factors = []
    risk_factor_details = []

    # Factor 1: Karnofsky Performance Status < 80%
    kps_below_80 = False
    if karnofsky_ps is not None:
        kps_below_80 = karnofsky_ps < 80
    else:
        exam = data.get("admission", {}).get("physical_examination", "") or ""
        pi = data.get("admission", {}).get("present_illness", "") or ""
        combined = (exam + " " + pi).lower()
        if combined:
            if "bedbound" in combined or "wheelchair" in combined or "non-ambulatory" in combined or "bedridden" in combined:
                kps_below_80 = True
            elif "ambulatory" in combined:
                # Ambulatory corresponds to ECOG 0-1 / KPS 80-100
                # "ambulatory with pain limitation" suggests KPS 80 (not < 80)
                kps_below_80 = False
            elif "pain limitation" in combined or "limited ambulation" in combined:
                kps_below_80 = True
    if kps_below_80:
        risk_factors.append("KPS < 80%")
    risk_factor_details.append({
        "factor": "Karnofsky Performance Status < 80%",
        "present": kps_below_80,
        "detail": f"KPS={'<80' if kps_below_80 else '>=80'} (inferred from clinical assessment)" if karnofsky_ps is None else f"KPS={karnofsky_ps}"
    })

    # Factor 2: Time from diagnosis to systemic therapy < 1 year
    time_less_than_1yr = False
    inferred_months = None
    if time_from_diagnosis_months is not None:
        time_less_than_1yr = time_from_diagnosis_months < 12
    else:
        pi = data.get("admission", {}).get("present_illness", "") or ""
        if pi:
            # Match patterns like "X months prior", "X months post", "X months ago"
            month_patterns = [
                r'(\d+)\s*months?\s*prior',
                r'(\d+)\s*months?\s*post',
                r'(\d+)\s*months?\s*ago',
                r'(\d+)\s*months?\s*(?:after|following|from)',
                r'post[- ]?(?:diagnosis|nephrectomy|op|surgery)[^\d]*(\d+)\s*months?',
                r'(\d+)\s*months?\s*post[- ]?(?:diagnosis|nephrectomy|op|surgery)',
            ]
            for pattern in month_patterns:
                match = re.search(pattern, pi.lower())
                if match:
                    inferred_months = int(match.group(1))
                    break

            if inferred_months is not None:
                time_less_than_1yr = inferred_months < 12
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

    # Factor 3: Hemoglobin < LLN
    hgb_below_lln = False
    hgb = lab.get("hemoglobin")
    hgb_lln = lab.get("hemoglobin_lln")
    if hgb is not None and hgb_lln is not None:
        hgb_below_lln = hgb < hgb_lln
    if hgb_below_lln:
        risk_factors.append("Hemoglobin < LLN")
    risk_factor_details.append({
        "factor": "Hemoglobin below LLN",
        "present": hgb_below_lln,
        "detail": f"Hgb={hgb} g/dL, LLN={hgb_lln} g/dL" if hgb is not None else "Data not available"
    })

    # Factor 4: Corrected calcium > ULN
    ca_above_uln = False
    ca = lab.get("corrected_calcium")
    ca_uln = lab.get("corrected_calcium_uln")
    if ca is not None and ca_uln is not None:
        ca_above_uln = ca > ca_uln
    if ca_above_uln:
        risk_factors.append("Corrected calcium > ULN")
    risk_factor_details.append({
        "factor": "Corrected calcium above ULN",
        "present": ca_above_uln,
        "detail": f"Ca={ca} mg/dL, ULN={ca_uln} mg/dL" if ca is not None else "Data not available"
    })

    # Factor 5: LDH > 1.5 x ULN
    ldh_above_1_5x = False
    ldh = lab.get("ldh")
    ldh_uln = lab.get("ldh_uln")
    ldh_threshold = None
    if ldh is not None and ldh_uln is not None:
        ldh_threshold = 1.5 * ldh_uln
        ldh_above_1_5x = ldh > ldh_threshold
    if ldh_above_1_5x:
        risk_factors.append("LDH > 1.5 x ULN")
    risk_factor_details.append({
        "factor": "LDH > 1.5 x ULN",
        "present": ldh_above_1_5x,
        "detail": f"LDH={ldh} U/L, ULN={ldh_uln} U/L, 1.5xULN={ldh_threshold} U/L" if ldh is not None else "Data not available"
    })

    # Determine risk category
    score = len(risk_factors)
    if score == 0:
        risk_category = "Favorable"
        median_os = "~30 months"
    elif score <= 2:
        risk_category = "Intermediate"
        median_os = "~14 months"
    else:
        risk_category = "Poor"
        median_os = "~5 months"

    return {
        "risk_factors_count": score,
        "risk_category": risk_category,
        "median_overall_survival": median_os,
        "risk_factors_present": risk_factors,
        "risk_factor_details": risk_factor_details
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate MSKCC/Motzer Score for Metastatic RCC"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for lookup"
    )
    parser.add_argument(
        "--karnofsky_ps",
        type=int,
        default=None,
        help="Override Karnofsky Performance Status (0-100)"
    )
    parser.add_argument(
        "--time_from_diagnosis_months",
        type=float,
        default=None,
        help="Override time from diagnosis in months"
    )
    args = parser.parse_args()

    # Fetch patient data from EHR
    data = await get_patient_data(args.patient_id)

    # Calculate MSKCC score
    result = calculate_mskcc(
        data,
        karnofsky_ps=args.karnofsky_ps,
        time_from_diagnosis_months=args.time_from_diagnosis_months
    )

    # Print detailed results
    print("=" * 70)
    print("MSKCC/Motzer Score for Metastatic Renal Cell Carcinoma")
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
    print(f"  MSKCC Risk Category: {result['risk_category']}")
    print(f"  Median Overall Survival: {result['median_overall_survival']}")
    print()

    print("Interpretation:")
    print("-" * 70)
    if result["risk_category"] == "Favorable":
        print("  Favorable risk (0 factors): Best prognosis. Standard first-line")
        print("  therapy with VEGF inhibitors or immunotherapy appropriate.")
        print("  Median OS ~30 months.")
    elif result["risk_category"] == "Intermediate":
        print("  Intermediate risk (1-2 factors): Most common category. Combination")
        print("  immunotherapy (e.g., nivolumab + ipilimumab) or VEGF-TKI +")
        print("  immunotherapy (e.g., pembrolizumab + axitinib) is preferred.")
        print("  Median OS ~14 months.")
    else:
        print("  Poor risk (3-5 factors): Worst prognosis. Aggressive systemic therapy")
        print("  warranted. Nivolumab + ipilimumab has shown benefit in poor-risk")
        print("  patients per CheckMate 214. Median OS ~5 months.")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())