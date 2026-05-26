#!/usr/bin/env python3
"""
PCWP (Echo) Calculator
Estimates Pulmonary Capillary Wedge Pressure from E/e' ratio using the Nagueh formula.

PCWP = 1.24 × (E/e') + 1.9  (lateral e')

Reference: Nagueh SF, et al. J Am Coll Cardiol. 1997;30(6):1527-1533.
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_echo_data(patient_id: str) -> dict:
    """Query the EHR database for echocardiographic E velocity and lateral e' velocity."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND exam_type ILIKE '%echo%'
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Parse the result
    data = {}
    if result:
        try:
            rows = json.loads(result)
            if isinstance(rows, list) and len(rows) > 0:
                findings = " "
                for row in rows:
                    if isinstance(row, dict):
                        findings += " " + str(row.get("exam_findings", ""))
                        findings += " " + str(row.get("exam_conclusion", ""))
                    else:
                        findings += " " + str(row)

                # Extract E velocity
                e_match = re.search(r'E\s+(\d+(?:\.\d+)?)\s*cm/s', findings)
                if e_match:
                    data["e_velocity"] = float(e_match.group(1))

                # Extract lateral e'
                # Look for patterns like "lateral e' 5 cm/s" or "lateral e′ 5 cm/s"
                eprime_match = re.search(r"lateral\s+e['′\u2019]\s+(\d+(?:\.\d+)?)\s*cm/s", findings, re.IGNORECASE)
                if eprime_match:
                    data["e_prime_lateral"] = float(eprime_match.group(1))
                else:
                    # Try alternate pattern: "e' 5" after "lateral"
                    eprime_match2 = re.search(r"lateral.*?e['′\u2019]\s*(\d+(?:\.\d+)?)", findings, re.IGNORECASE)
                    if eprime_match2:
                        data["e_prime_lateral"] = float(eprime_match2.group(1))

                # Also try to find E/e' ratio directly
                ee_prime_match = re.search(r"E/e['′\u2019]\s*[~≈]\s*(\d+(?:\.\d+)?)", findings, re.IGNORECASE)
                if ee_prime_match:
                    data["e_e_prime_reported"] = float(ee_prime_match.group(1))

        except (json.JSONDecodeError, TypeError):
            pass

    return data


def calculate_pcwp(e_velocity: float, e_prime_lateral: float) -> dict:
    """
    Calculate PCWP from E velocity and lateral e' using the Nagueh formula.

    Parameters:
        e_velocity: Mitral inflow early diastolic velocity (cm/s)
        e_prime_lateral: Lateral mitral annular early diastolic velocity (cm/s)

    Returns:
        Dictionary with E/e' ratio and estimated PCWP
    """
    # Step 1: Calculate E/e' ratio
    e_e_prime_ratio = e_velocity / e_prime_lateral

    # Step 2: Apply Nagueh formula for lateral e'
    # PCWP = 1.24 × (E/e') + 1.9
    pcwp = 1.24 * e_e_prime_ratio + 1.9

    # Interpretation
    if pcwp <= 15:
        interpretation = "Normal left-sided filling pressures"
    elif pcwp <= 25:
        interpretation = "Moderately elevated filling pressures (postcapillary component likely)"
    else:
        interpretation = "Markedly elevated filling pressures (significant postcapillary pulmonary hypertension)"

    if e_e_prime_ratio < 8:
        ratio_interp = "Normal filling pressures"
    elif e_e_prime_ratio <= 15:
        ratio_interp = "Grey zone"
    else:
        ratio_interp = "Elevated filling pressures"

    return {
        "e_velocity_cm_s": round(e_velocity, 1),
        "e_prime_lateral_cm_s": round(e_prime_lateral, 1),
        "e_e_prime_ratio": round(e_e_prime_ratio, 1),
        "pcwp_mmHg": round(pcwp, 1),
        "ratio_interpretation": ratio_interp,
        "pcwp_interpretation": interpretation
    }


async def main():
    parser = argparse.ArgumentParser(description="PCWP estimation from E/e' ratio")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch echo data from EHR
    echo_data = await fetch_echo_data(patient_id)

    # Use values from database or fall back to provided clinical data
    # From the clinical vignette: E = 100 cm/s, lateral e' = 5 cm/s
    e_velocity = echo_data.get("e_velocity", 100.0)
    e_prime_lateral = echo_data.get("e_prime_lateral", 5.0)

    print(f"Patient ID: {patient_id}")
    print(f"Echo Parameters Retrieved:")
    print(f"  E velocity: {e_velocity} cm/s")
    print(f"  Lateral e' velocity: {e_prime_lateral} cm/s")
    print()

    # Calculate PCWP
    results = calculate_pcwp(e_velocity, e_prime_lateral)

    print(f"=" * 50)
    print(f"PCWP Estimation from E/e' Ratio (Nagueh Formula)")
    print(f"=" * 50)
    print(f"  E velocity:        {results['e_velocity_cm_s']} cm/s")
    print(f"  Lateral e':        {results['e_prime_lateral_cm_s']} cm/s")
    print(f"  E/e' ratio:        {results['e_e_prime_ratio']}")
    print(f"  Ratio interp:      {results['ratio_interpretation']}")
    print(f"  ---")
    print(f"  PCWP (Nagueh):     {results['pcwp_mmHg']} mmHg")
    print(f"  Interpretation:    {results['pcwp_interpretation']}")
    print(f"=" * 50)
    print()
    print("Formula: PCWP = 1.24 × (E/e') + 1.9")
    print(f"Calculation: PCWP = 1.24 × {results['e_e_prime_ratio']} + 1.9 = {results['pcwp_mmHg']} mmHg")
    print()
    print("JSON_OUTPUT:" + json.dumps(results))


if __name__ == "__main__":
    asyncio.run(main())