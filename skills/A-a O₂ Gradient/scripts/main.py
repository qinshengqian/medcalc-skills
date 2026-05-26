#!/usr/bin/env python3
"""
A-a O₂ Gradient Calculator

Calculates the Alveolar-arterial oxygen gradient (A-a gradient) to assess
gas exchange efficiency and differentiate V/Q mismatch from true shunt.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


def unwrap_mcp_result(raw_result):
    """Unwrap MCP SQL result format: [{'sql_id': N, 'result': [rows...]}] -> [rows...]"""
    parsed = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict) and 'result' in parsed[0]:
        inner = parsed[0]['result']
        # inner could be a string (e.g. 'Query executed successfully...') or a list of dicts
        if isinstance(inner, list):
            return inner
        return []
    if isinstance(parsed, list):
        return parsed
    return []


async def fetch_patient_data(patient_id: str, fio2_override: float = None) -> dict:
    """Fetch all required data from EHR database for A-a gradient calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query ABG data from laboratory_result
    lab_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%PaCO2%'
        OR test_item_name ILIKE '%pCO2%'
        OR test_item_name ILIKE '%paco2%'
        OR test_item_name ILIKE '%pcO2%'
        OR test_item_name ILIKE '%PaO2%'
        OR test_item_name ILIKE '%pO2%'
        OR test_item_name ILIKE '%pao2%'
        OR test_item_name ILIKE '%po2%'
        OR test_item_name ILIKE '%FiO2%'
        OR test_item_name ILIKE '%FIO2%'
        OR test_item_name ILIKE '%fio2%'
        OR test_item_name ILIKE '%pH%'
        OR test_item_name ILIKE '%HCO3%'
        OR test_item_name ILIKE '%bicarb%')
    ORDER BY report_time DESC NULLS LAST
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    lab_rows = unwrap_mcp_result(result)

    # Parse ABG values - take the most recent values
    pao2 = None
    paco2 = None
    fio2 = None
    ph = None
    hco3 = None

    for row in lab_rows:
        item_name = row.get("test_item_name", "").strip().lower()
        test_result = row.get("test_result", "")

        try:
            if ("paco2" in item_name or "pco2" in item_name) and paco2 is None:
                paco2 = float(test_result)
            elif ("pao2" in item_name or "po2" in item_name) and pao2 is None:
                pao2 = float(test_result)
            elif "fio2" in item_name and fio2 is None:
                fio2 = float(test_result)
            elif (item_name == "ph" or "ph " in item_name or item_name.startswith("ph")) and ph is None:
                ph = float(test_result)
            elif ("hco3" in item_name or "bicarb" in item_name) and hco3 is None:
                hco3 = float(test_result)
        except (ValueError, TypeError):
            continue

    # Query for patient age
    age_query = f"""
    SELECT v.patient_age, p.gender
    FROM patient_information p
    LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id
    WHERE p.patient_id = '{patient_id}'
    LIMIT 1
    """

    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": age_query}
    )

    age_rows = unwrap_mcp_result(age_result)
    age = None
    gender = None
    if age_rows and isinstance(age_rows, list) and len(age_rows) > 0:
        age = age_rows[0].get("patient_age")
        gender = age_rows[0].get("gender")

    # Fallback: try examination_report for age
    if age is None:
        er_query = f"""
        SELECT DISTINCT patient_age
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND patient_age IS NOT NULL
        LIMIT 1
        """
        er_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": er_query}
        )
        er_rows = unwrap_mcp_result(er_result)
        if er_rows and isinstance(er_rows, list) and len(er_rows) > 0:
            age = er_rows[0].get("patient_age")

    # Fallback: compute from birth_date
    if age is None:
        bd_query = f"""
        SELECT birth_date FROM patient_information
        WHERE patient_id = '{patient_id}'
        """
        bd_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": bd_query}
        )
        bd_rows = unwrap_mcp_result(bd_result)
        if bd_rows and isinstance(bd_rows, list) and len(bd_rows) > 0 and bd_rows[0].get("birth_date"):
            from datetime import datetime
            birth_date = bd_rows[0]["birth_date"]
            age = (datetime.now() - datetime.strptime(birth_date, "%Y-%m-%d")).days // 365

    await manager.cleanup()

    return {
        "PaO2": pao2,
        "PaCO2": paco2,
        "FiO2": fio2,
        "pH": ph,
        "HCO3": hco3,
        "age": age,
        "gender": gender
    }


def calculate_aa_gradient(pao2: float, paco2: float, fio2: float, age: int) -> dict:
    """
    Calculate the A-a O₂ Gradient.

    PAO2 = FiO2 × (Patm - PH2O) - (PaCO2 / RQ)
    A-a Gradient = PAO2 - PaO2
    Expected A-a Gradient = (Age / 4) + 4
    """
    # Constants
    Patm = 760  # mmHg atmospheric pressure at sea level
    PH2O = 47   # mmHg water vapor pressure at 37°C
    RQ = 0.8    # Respiratory quotient

    # Convert FiO2 from percentage to decimal if needed
    if fio2 > 1:
        fio2_decimal = fio2 / 100.0
    else:
        fio2_decimal = fio2

    # Step 1: Calculate PAO2 using the Alveolar Gas Equation
    pao2_alveolar = fio2_decimal * (Patm - PH2O) - (paco2 / RQ)

    # Step 2: Calculate A-a Gradient
    aa_gradient = pao2_alveolar - pao2

    # Step 3: Calculate Age-Adjusted Expected A-a Gradient
    expected_aa_gradient = (age / 4.0) + 4

    # Step 4: Calculate ratio of observed to expected
    ratio = aa_gradient / expected_aa_gradient if expected_aa_gradient > 0 else None

    # P/F ratio
    pf_ratio = pao2 / fio2_decimal

    return {
        "PAO2": round(pao2_alveolar, 2),
        "Aa_gradient": round(aa_gradient, 2),
        "expected_Aa_gradient": round(expected_aa_gradient, 2),
        "ratio_observed_to_expected": round(ratio, 2) if ratio else None,
        "PF_ratio": round(pf_ratio, 1),
        "inputs": {
            "PaO2": pao2,
            "PaCO2": paco2,
            "FiO2_percent": fio2_decimal * 100,
            "FiO2_fraction": fio2_decimal,
            "age": age
        }
    }


def interpret_results(results: dict) -> str:
    """Provide clinical interpretation."""
    ratio = results["ratio_observed_to_expected"]
    aa = results["Aa_gradient"]
    expected = results["expected_Aa_gradient"]
    pf = results["PF_ratio"]

    if ratio is None:
        return "Unable to interpret."

    lines = []
    lines.append(f"The A-a gradient of {aa:.1f} mmHg is ")

    if ratio <= 1:
        lines.append(f"NORMAL compared to the age-adjusted expected value of {expected:.1f} mmHg.")
        lines.append("Any hypoxemia is likely due to hypoventilation or low FiO2, not intrinsic lung disease.")
    elif ratio <= 2:
        lines.append(f"MILDLY ELEVATED compared to the age-adjusted expected value of {expected:.1f} mmHg ({ratio:.1f}x expected).")
        lines.append("Suggests mild V/Q mismatch. Weaning may be feasible with close monitoring.")
    elif ratio <= 4:
        lines.append(f"MODERATELY ELEVATED compared to the age-adjusted expected value of {expected:.1f} mmHg ({ratio:.1f}x expected).")
        lines.append("Indicates significant V/Q mismatch with possible early shunt component.")
        lines.append("Consider recruitment maneuvers and careful assessment before SBT.")
    else:
        lines.append(f"SEVERELY ELEVATED compared to the age-adjusted expected value of {expected:.1f} mmHg ({ratio:.1f}x expected).")
        lines.append("Indicates marked intrapulmonary shunt and/or severe V/Q mismatch.")
        lines.append("This is consistent with significant parenchymal lung disease (e.g., ARDS, pneumonia).")
        lines.append("Recruitment strategies and sustained ventilatory support are recommended before weaning.")

    # P/F context
    lines.append("")
    lines.append(f"P/F Ratio: {pf:.0f} mmHg")
    if pf < 100:
        lines.append("Consistent with severe ARDS (Berlin criteria: P/F < 100)")
    elif pf < 200:
        lines.append("Consistent with moderate ARDS (Berlin criteria: 100 <= P/F < 200)")
    elif pf < 300:
        lines.append("Consistent with mild ARDS (Berlin criteria: 200 <= P/F < 300)")
    else:
        lines.append("P/F ratio above ARDS threshold")

    return "\n".join(lines)


async def main():
    parser = argparse.ArgumentParser(description="A-a O2 Gradient Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--fio2", type=float, required=False, help="FiO2 as decimal (e.g. 0.30 for 30%). Overrides database value.")
    parser.add_argument("--pao2", type=float, required=False, help="PaO2 in mmHg. Overrides database value.")
    parser.add_argument("--paco2", type=float, required=False, help="PaCO2 in mmHg. Overrides database value.")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    if not data:
        print(f"ERROR: No data found for patient {patient_id}")
        sys.exit(1)

    # Override with command-line arguments if provided
    if args.fio2 is not None:
        data["FiO2"] = args.fio2
    if args.pao2 is not None:
        data["PaO2"] = args.pao2
    if args.paco2 is not None:
        data["PaCO2"] = args.paco2

    # Validate required inputs
    missing = []
    if data["PaO2"] is None:
        missing.append("PaO2")
    if data["PaCO2"] is None:
        missing.append("PaCO2")
    if data["FiO2"] is None:
        missing.append("FiO2")
    if data["age"] is None:
        missing.append("age")

    if missing:
        print(f"ERROR: Missing required inputs: {', '.join(missing)}")
        print(f"Available data: {json.dumps(data, indent=2, default=str)}")
        sys.exit(1)

    # Calculate A-a gradient
    results = calculate_aa_gradient(
        pao2=data["PaO2"],
        paco2=data["PaCO2"],
        fio2=data["FiO2"],
        age=data["age"]
    )

    # Print formatted results
    print("=" * 65)
    print("       A-a O2 Gradient Assessment")
    print("=" * 65)
    print(f"  Patient ID:              {patient_id}")
    print(f"  Age:                     {results['inputs']['age']} years")
    print("-" * 65)
    print("  Input Parameters:")
    print(f"    FiO2:                  {results['inputs']['FiO2_percent']:.0f}%")
    print(f"    PaO2:                  {results['inputs']['PaO2']:.1f} mmHg")
    print(f"    PaCO2:                 {results['inputs']['PaCO2']:.1f} mmHg")
    print("-" * 65)
    print("  Alveolar Gas Equation:")
    print(f"    PAO2 = FiO2 x (Patm - PH2O) - (PaCO2 / RQ)")
    f = results['inputs']['FiO2_fraction']
    pc = results['inputs']['PaCO2']
    print(f"    PAO2 = {f:.2f} x (760 - 47) - ({pc:.1f} / 0.8)")
    print(f"    PAO2 = {f:.2f} x 713 - {pc/0.8:.2f}")
    print(f"    PAO2 = {f*713:.2f} - {pc/0.8:.2f}")
    print(f"    PAO2 = {results['PAO2']:.2f} mmHg")
    print("-" * 65)
    print("  Calculated Results:")
    print(f"    A-a Gradient:          {results['Aa_gradient']:.2f} mmHg")
    print(f"    Expected A-a (age):    {results['expected_Aa_gradient']:.2f} mmHg")
    print(f"    Obs/Expected Ratio:    {results['ratio_observed_to_expected']:.2f}x")
    print(f"    P/F Ratio:             {results['PF_ratio']:.1f} mmHg")
    print("-" * 65)
    print("  Interpretation:")
    interp = interpret_results(results)
    for line in interp.split("\n"):
        print(f"    {line}")
    print("=" * 65)

    # JSON output
    print("\n--- JSON Output ---")
    output = {**results, "interpretation": interp}
    print(json.dumps(output, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
