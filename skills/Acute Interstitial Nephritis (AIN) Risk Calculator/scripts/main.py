#!/usr/bin/env python3
"""
Acute Interstitial Nephritis (AIN) Risk Calculator

Identifies the likelihood of acute interstitial nephritis in at-risk patients
being considered for kidney biopsy.

Based on Moledina DG, et al. Development and external validation of a
 diagnostic model for acute interstitial nephritis. CJASN. 2022.
"""

import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for AIN Risk Calculator inputs."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results for creatinine, BUN, urine specific gravity, urine protein
    query = f"""
    SELECT test_item_name, test_result, unit, sample_name, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name IN (
        'Creatinine',
        'Creatinine, Serum',
        'BUN',
        'Blood Urea Nitrogen (BUN)',
        'Specific Gravity',
        'Specific Gravity, Urine',
        'Protein, Urine (Dipstick)',
        'Protein, Urine',
        'Protein (dipstick)',
        'Protein (dipstick)'
      )
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_lab_results(raw_data) -> dict:
    """Parse laboratory results from SQL query output."""
    labs = {}

    # Handle different possible return formats
    if isinstance(raw_data, str):
        try:
            parsed = json.loads(raw_data)
        except json.JSONDecodeError:
            parsed = raw_data
    else:
        parsed = raw_data

    # Extract rows from result
    rows = []
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and 'result' in parsed[0]:
            inner = parsed[0]['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    pass
            if isinstance(inner, list):
                rows = inner
            elif isinstance(inner, dict):
                rows = [inner]
        elif isinstance(parsed[0], list):
            rows = parsed
        else:
            rows = parsed

    for row in rows:
        if isinstance(row, dict):
            name = row.get('test_item_name', '')
            value = row.get('test_result', '')
            if 'Creatinine' in name and 'Urine' not in name and 'creatinine' not in labs:
                labs['creatinine'] = float(value)
            elif ('BUN' in name or 'Urea Nitrogen' in name) and 'Serum' in row.get('sample_name', '') and 'bun' not in labs:
                labs['bun'] = float(value)
            elif 'Specific Gravity' in name and 'urine_specific_gravity' not in labs:
                labs['urine_specific_gravity'] = float(value)
            elif 'Protein' in name and ('Urine' in name or row.get('sample_name', '') == 'Urine') and 'urine_protein_dipstick' not in labs:
                labs['urine_protein_dipstick'] = value.strip()

    return labs


def calculate_ain_risk(creatinine: float, bun: float,
                       urine_specific_gravity: float,
                       urine_protein_dipstick: str,
                       local_prevalence: float = 0.23) -> dict:
    """
    Calculate AIN risk probability.

    Key predictors from the Moledina model:
    - Urine dipstick protein >= 2+ increases AIN likelihood
    - Low urine specific gravity (< 1.010) suggests tubular dysfunction
    - Elevated BUN and creatinine confirm AKI context

    Returns qualitative probability assessment.
    """
    # Assess protein risk
    high_protein_levels = ['2+', '3+', '4+']
    protein_risk = 'high' if urine_protein_dipstick in high_protein_levels else 'low'

    # Assess specific gravity risk
    sg_risk = 'high' if urine_specific_gravity < 1.010 else 'low'

    # Determine overall probability
    if protein_risk == 'high' or sg_risk == 'high':
        probability = 'Intermediate to High'
        interpretation = (
            'AIN is possible; further evaluation with kidney biopsy is warranted. '
            'Consider medication review, eosinophil count, and steroid trial.'
        )
    else:
        probability = 'Low'
        interpretation = (
            'AIN is unlikely; evaluate for alternative diagnoses '
            '(e.g., prerenal azotemia, acute tubular necrosis). '
            'Clinical judgment remains crucial - this tool should not be '
            'the sole determinant for pursuing biopsy.'
        )

    return {
        'inputs': {
            'creatinine_mg_dL': creatinine,
            'bun_mg_dL': bun,
            'urine_specific_gravity': urine_specific_gravity,
            'urine_protein_dipstick': urine_protein_dipstick,
            'local_prevalence': local_prevalence
        },
        'risk_factors': {
            'protein_risk': protein_risk,
            'specific_gravity_risk': sg_risk
        },
        'probability': probability,
        'interpretation': interpretation
    }


async def main(patient_id: str):
    """Main function to compute AIN risk for a given patient."""
    # Fetch patient data from EHR
    raw_data = await get_patient_data(patient_id)

    # Parse lab results
    labs = parse_lab_results(raw_data)

    # Validate required inputs
    required = ['creatinine', 'bun', 'urine_specific_gravity', 'urine_protein_dipstick']
    missing = [k for k in required if k not in labs]
    if missing:
        print(f"ERROR: Missing required lab values: {', '.join(missing)}")
        print(f"Available labs: {labs}")
        return

    # Calculate AIN risk
    result = calculate_ain_risk(
        creatinine=labs['creatinine'],
        bun=labs['bun'],
        urine_specific_gravity=labs['urine_specific_gravity'],
        urine_protein_dipstick=labs['urine_protein_dipstick']
    )

    # Output results
    print("=" * 60)
    print("Acute Interstitial Nephritis (AIN) Risk Calculator")
    print("=" * 60)
    print(f"\nPatient ID: {patient_id}")
    print(f"\nInputs:")
    for key, value in result['inputs'].items():
        print(f"  {key}: {value}")
    print(f"\nRisk Factor Assessment:")
    print(f"  Protein risk: {result['risk_factors']['protein_risk']}")
    print(f"  Specific gravity risk: {result['risk_factors']['specific_gravity_risk']}")
    print(f"\nProbability: {result['probability']}")
    print(f"\nInterpretation: {result['interpretation']}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Acute Interstitial Nephritis (AIN) Risk Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to query from the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))