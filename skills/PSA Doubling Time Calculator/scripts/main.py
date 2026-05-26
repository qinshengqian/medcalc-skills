#!/usr/bin/env python3
"""
PSA Doubling Time (PSADT) Calculator

Calculates PSA Doubling Time from serial PSA measurements using log-linear regression.
Retrieves PSA values from the EHR database for a given patient.
"""

import argparse
import asyncio
import math
import os
import json
from datetime import datetime

import numpy as np

from mymcp.manager import MCPManager


async def fetch_psa_data(patient_id: str):
    """Fetch PSA values and dates from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT test_result, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '%PSA%'
    ORDER BY report_time ASC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the result
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    # The MCP SQL executor returns a nested structure:
    # [{"sql_id": 0, "result": [...actual rows...]}]
    # Extract the actual rows from the nested structure
    rows = []
    if isinstance(data, list) and len(data) > 0:
        if isinstance(data[0], dict) and "result" in data[0]:
            rows = data[0]["result"]
        else:
            rows = data

    psa_values = []
    dates = []

    for row in rows:
        try:
            psa_val = float(row["test_result"])
            date_val = datetime.strptime(row["report_time"], "%Y-%m-%d %H:%M:%S")
            psa_values.append(psa_val)
            dates.append(date_val)
        except (ValueError, TypeError, KeyError):
            continue

    return psa_values, dates


def calculate_psadt(psa_values, dates):
    """
    Calculate PSA Doubling Time using log-linear regression.

    PSADT = ln(2) / slope, where slope is from linear regression of ln(PSA) vs time.

    Parameters:
        psa_values: list of float PSA values
        dates: list of datetime objects corresponding to each PSA measurement

    Returns:
        dict with PSADT metrics
    """
    if len(psa_values) < 2:
        return {
            "error": "Insufficient PSA data points (need at least 2)",
            "num_points": len(psa_values)
        }

    # Calculate time in months from first measurement
    t0 = dates[0]
    time_months = [(d - t0).days / 30.44 for d in dates]

    # Calculate ln(PSA)
    ln_psa = [math.log(p) for p in psa_values]

    # Linear regression of ln(PSA) vs time
    x = np.array(time_months)
    y = np.array(ln_psa)

    slope, intercept = np.polyfit(x, y, 1)

    # Calculate R-squared
    y_pred = slope * x + intercept
    ss_res = np.sum((y - y_pred) ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 1.0

    # Calculate PSADT
    if slope > 0:
        psadt_months = math.log(2) / slope
        psadt_years = psadt_months / 12
    else:
        psadt_months = float('inf')
        psadt_years = float('inf')

    # Calculate PSA velocity (linear, ng/mL/year)
    total_months = time_months[-1] - time_months[0]
    if total_months > 0:
        psa_velocity = (psa_values[-1] - psa_values[0]) / (total_months / 12)
    else:
        psa_velocity = 0.0

    # Interpretation
    if psadt_years == float('inf'):
        interpretation = "PSA is not rising; PSADT not applicable"
    elif psadt_years < 1:
        interpretation = "Very rapid rise; strongly suggests aggressive disease; urgent re-evaluation warranted"
    elif psadt_years < 3:
        interpretation = "Rapid rise; concerning for aggressive biology; often triggers intervention even in active surveillance"
    elif psadt_years < 10:
        interpretation = "Moderate rise; requires ongoing monitoring; may continue active surveillance if other parameters stable"
    else:
        interpretation = "Very slow rise; consistent with indolent disease or benign BPH progression"

    return {
        "num_psa_values": len(psa_values),
        "date_range": f"{dates[0].strftime('%Y-%m-%d')} to {dates[-1].strftime('%Y-%m-%d')}",
        "observation_period_months": round(total_months, 1),
        "psa_first": psa_values[0],
        "psa_last": psa_values[-1],
        "regression_slope_per_month": round(slope, 6),
        "regression_slope_per_year": round(slope * 12, 6),
        "r_squared": round(r_squared, 4),
        "psadt_months": round(psadt_months, 1),
        "psadt_years": round(psadt_years, 1),
        "psa_velocity_ng_ml_year": round(psa_velocity, 2),
        "interpretation": interpretation
    }


async def main():
    parser = argparse.ArgumentParser(description="PSA Doubling Time Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch PSA data
    psa_values, dates = await fetch_psa_data(patient_id)

    print(f"Patient ID: {patient_id}")
    print(f"Number of PSA values found: {len(psa_values)}")

    if len(psa_values) < 2:
        print("ERROR: Insufficient PSA data points (need at least 2)")
        return

    # Display data points
    print("\nPSA Data Points:")
    for i, (psa, date) in enumerate(zip(psa_values, dates)):
        print(f"  {date.strftime('%Y-%m-%d')}: {psa} ng/mL")

    # Calculate PSADT
    result = calculate_psadt(psa_values, dates)

    print("\n--- PSA Doubling Time Results ---")
    print(f"Observation Period: {result['observation_period_months']} months ({result['date_range']})")
    print(f"PSA Range: {result['psa_first']} → {result['psa_last']} ng/mL")
    print(f"Regression Slope: {result['regression_slope_per_year']} per year")
    print(f"R-squared: {result['r_squared']}")
    print(f"PSA Doubling Time: {result['psadt_months']} months ({result['psadt_years']} years)")
    print(f"PSA Velocity: {result['psa_velocity_ng_ml_year']} ng/mL/year")
    print(f"\nInterpretation: {result['interpretation']}")


if __name__ == "__main__":
    asyncio.run(main())
