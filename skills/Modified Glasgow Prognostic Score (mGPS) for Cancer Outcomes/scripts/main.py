#!/usr/bin/env python3
"""
Modified Glasgow Prognostic Score (mGPS) Calculator for Cancer Outcomes

Assesses systemic inflammatory and nutritional status using CRP and Albumin
with modified scoring that reflects the prognostic primacy of inflammation.
Score range: 0-2 (higher = worse prognosis)

mGPS scoring:
- CRP ≤ 10 mg/L → Score 0 (regardless of albumin)
- CRP > 10 mg/L AND Albumin ≥ 3.5 g/dL → Score 1
- CRP > 10 mg/L AND Albumin < 3.5 g/dL → Score 2
"""

import os
import argparse
import asyncio
import json
from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str, manager: MCPManager) -> dict:
    """Query CRP and Albumin from the laboratory_result table."""
    lab_items = {
        'crp': ['CRP', 'C-Reactive Protein', 'C reactive protein', 'CRP(hs)'],
        'albumin': ['Albumin', 'albumin']
    }
    lab_exclusions = {
        'albumin': ['calcium', 'corrected', 'urine', 'urinary', '24h', 'microalbumin', 'glycated', 'ALB/Cr', 'ratio', 'creatinine', 'globulin', 'alkaline', 'bilirubin']
    }

    results = {}

    for key, names in lab_items.items():
        conditions = ' OR '.join([f"test_item_name ILIKE '%{n}%'" for n in names])
        exclusion_list = lab_exclusions.get(key, [])
        exclusion_clause = ''
        if exclusion_list:
            exclusion_parts = ' AND '.join([f"test_item_name NOT ILIKE '%{exc}%'" for exc in exclusion_list])
            exclusion_clause = f' AND ({exclusion_parts})'
        query = f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND ({conditions}){exclusion_clause}
            ORDER BY report_time DESC
            LIMIT 5
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )

        if isinstance(result, str):
            parsed = json.loads(result)
            rows = parsed if isinstance(parsed, list) else parsed.get('result', [])
        elif isinstance(result, list):
            rows = result
        elif isinstance(result, dict):
            rows = result.get('result', [])
        else:
            rows = []

        # Unwrap nested SQL result structure: [{"sql_id": 0, "result": [...]}]
        if rows and isinstance(rows, list) and len(rows) > 0:
            first = rows[0]
            if isinstance(first, dict) and 'result' in first:
                rows = first['result']
        # Physiological range checks for validation
        valid_ranges = {
            'crp': (0, 500),      # CRP in mg/L
            'albumin': (0.5, 6.0)  # Albumin in g/dL
        }
        if rows:
            for row in rows:
                try:
                    val = float(row['test_result'])
                    lo, hi = valid_ranges.get(key, (float('-inf'), float('inf')))
                    if val < lo or val > hi:
                        continue  # Skip physiologically implausible values
                    results[key] = {
                        'value': val,
                        'unit': row['unit'],
                        'test_name': row['test_item_name'],
                        'normal_low': row['normal_low'],
                        'normal_high': row['normal_high']
                    }
                    break
                except (ValueError, TypeError):
                    continue

    return results


def calculate_mgps(crp_mg_l: float, albumin_g_dl: float) -> dict:
    """
    Calculate Modified Glasgow Prognostic Score.

    mGPS scoring:
    - CRP ≤ 10 mg/L → Score 0 (regardless of albumin)
    - CRP > 10 mg/L AND Albumin ≥ 3.5 g/dL → Score 1
    - CRP > 10 mg/L AND Albumin < 3.5 g/dL → Score 2
    """
    if crp_mg_l <= 10:
        mgps_score = 0
        crp_elevated = False
        albumin_low = albumin_g_dl < 3.5
    else:
        crp_elevated = True
        if albumin_g_dl >= 3.5:
            mgps_score = 1
            albumin_low = False
        else:
            mgps_score = 2
            albumin_low = True

    risk_categories = {
        0: "Low risk — no evidence of systemic inflammatory response; favorable prognostic group",
        1: "Intermediate risk — systemic inflammation present with adequate nutritional reserves",
        2: "High risk — both systemic inflammation and nutritional depletion; worst overall survival"
    }

    risk_category = risk_categories.get(mgps_score, "Unknown")

    return {
        'mgps_score': mgps_score,
        'crp_elevated': crp_elevated,
        'albumin_low': albumin_low,
        'risk_category': risk_category
    }


async def main(patient_id: str):
    """Main function to compute mGPS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get lab values
        lab_values = await get_lab_values(patient_id, manager)

        if 'crp' not in lab_values or 'albumin' not in lab_values:
            missing = []
            if 'crp' not in lab_values:
                missing.append('CRP')
            if 'albumin' not in lab_values:
                missing.append('Albumin')
            print(f"ERROR: Missing required lab values: {', '.join(missing)}")
            return

        crp_value = lab_values['crp']['value']
        crp_unit = lab_values['crp']['unit']
        albumin_value = lab_values['albumin']['value']
        albumin_unit = lab_values['albumin']['unit']

        print(f"=" * 60)
        print(f"Modified Glasgow Prognostic Score (mGPS) Calculation")
        print(f"Patient ID: {patient_id}")
        print(f"=" * 60)
        print()
        print(f"--- Input Values ---")
        print(f"C-Reactive Protein (CRP): {crp_value} {crp_unit}")
        print(f"  (Reference range: {lab_values['crp']['normal_low']}-{lab_values['crp']['normal_high']} {crp_unit})")
        if crp_value <= 10:
            print(f"  CRP ≤ 10 mg/L? Yes → Score 0 (albumin not scored)")
        else:
            print(f"  CRP > 10 mg/L? Yes → proceed to albumin scoring")
        print()
        print(f"Serum Albumin: {albumin_value} {albumin_unit}")
        print(f"  (Reference range: {lab_values['albumin']['normal_low']}-{lab_values['albumin']['normal_high']} {albumin_unit})")
        if crp_value > 10:
            if albumin_value >= 3.5:
                print(f"  Albumin ≥ 3.5 g/dL? Yes → no additional point (subtotal: 1)")
            else:
                print(f"  Albumin < 3.5 g/dL? Yes → additional +1 point (subtotal: 2)")
        else:
            print(f"  Albumin not scored (CRP ≤ 10 mg/L per mGPS rules)")
        print()

        # Step 2: Calculate mGPS
        result = calculate_mgps(crp_value, albumin_value)

        print(f"--- Results ---")
        print(f"Modified Glasgow Prognostic Score: {result['mgps_score']}")
        print(f"  CRP elevated (>10 mg/L): {'Yes' if result['crp_elevated'] else 'No'}")
        print(f"  Albumin low (<3.5 g/dL): {'Yes' if result['albumin_low'] else 'No'}")
        print()
        print(f"Risk Category: {result['risk_category']}")
        print()
        print(f"--- Interpretation ---")
        if result['mgps_score'] == 0:
            print("mGPS 0: Low risk. No evidence of systemic inflammatory response.")
            print("Both inflammatory and nutritional markers are within favorable range.")
            print("Favorable prognostic group with expected best overall survival.")
            print("Standard treatment and monitoring are appropriate.")
        elif result['mgps_score'] == 1:
            print("mGPS 1: Intermediate risk. Systemic inflammation is present (elevated CRP)")
            print("but nutritional reserves appear adequate (normal albumin).")
            print("Intermediate survival outcomes across cancer types.")
            print("Consider closer monitoring during treatment and nutritional assessment.")
        else:
            print("mGPS 2: High risk. Both systemic inflammation (elevated CRP) AND")
            print("nutritional depletion (low albumin) are present.")
            print("Significant inflammatory-nutritional burden signals a higher-risk phenotype.")
            print("This profile correlates with more aggressive disease biology and poorer outcomes.")
            print("Consider more aggressive supportive care measures including:")
            print("  - Intensive nutritional intervention and dietary counseling")
            print("  - Close monitoring for treatment-related toxicity")
            print("  - Early assessment for dose modifications if tolerance issues arise")
            print("  - Integration into overall prognosis discussions alongside other indices")
            print("  - More frequent reassessment of nutritional and inflammatory status")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Modified Glasgow Prognostic Score (mGPS)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))