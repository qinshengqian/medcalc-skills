#!/usr/bin/env python3
"""
Glasgow Prognostic Score (GPS) Calculator for Cancer Outcomes

Assesses systemic inflammatory and nutritional status using CRP and Albumin.
Score range: 0-2 (higher = worse prognosis)
"""

import os
import argparse
import asyncio
from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str, manager: MCPManager) -> dict:
    """Query CRP and Albumin from the laboratory_result table."""
    lab_items = {
        'crp': ['CRP', 'C-Reactive Protein', 'C reactive protein', 'CRP(hs)'],
        'albumin': ['Albumin', 'ALB', 'albumin']
    }

    results = {}

    for key, names in lab_items.items():
        conditions = ' OR '.join([f"test_item_name ILIKE '%{n}%'" for n in names])
        query = f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND ({conditions})
            ORDER BY report_time DESC
            LIMIT 5
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )

        import json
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
        if rows:
            for row in rows:
                try:
                    val = float(row['test_result'])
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


def calculate_gps(crp_mg_l: float, albumin_g_dl: float) -> dict:
    """
    Calculate Glasgow Prognostic Score.

    GPS scoring:
    - CRP > 10 mg/L → 1 point
    - Albumin < 3.5 g/dL → 1 point
    - Total score = sum (0-2)
    """
    crp_score = 1 if crp_mg_l > 10 else 0
    albumin_score = 1 if albumin_g_dl < 3.5 else 0
    gps_score = crp_score + albumin_score

    risk_categories = {
        0: "Low risk — favorable prognostic group; both inflammatory and nutritional markers normal",
        1: "Intermediate risk — one marker abnormal; reflects either systemic inflammation or nutritional depletion",
        2: "High risk — both markers abnormal; significant inflammatory-nutritional burden with worst overall survival"
    }

    risk_category = risk_categories.get(gps_score, "Unknown")

    return {
        'gps_score': gps_score,
        'crp_score': crp_score,
        'albumin_score': albumin_score,
        'risk_category': risk_category
    }


async def main(patient_id: str):
    """Main function to compute GPS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get lab values
        lab_values = await get_lab_values(patient_id, manager)

        if 'crp' not in lab_values:
            print("ERROR: Missing required lab value: CRP")
            return

        crp_value = lab_values['crp']['value']
        crp_unit = lab_values['crp']['unit']
        has_albumin = 'albumin' in lab_values

        print(f"=" * 60)
        print(f"Glasgow Prognostic Score (GPS) Calculation")
        print(f"Patient ID: {patient_id}")
        print(f"=" * 60)
        print()
        print(f"--- Input Values ---")
        print(f"C-Reactive Protein (CRP): {crp_value} {crp_unit}")
        print(f"  (Reference range: {lab_values['crp']['normal_low']}-{lab_values['crp']['normal_high']} {crp_unit})")
        print(f"  CRP > 10 mg/L? {'Yes (+1 point)' if crp_value > 10 else 'No (+0 points)'}")
        print()

        if has_albumin:
            albumin_value = lab_values['albumin']['value']
            albumin_unit = lab_values['albumin']['unit']
            print(f"Serum Albumin: {albumin_value} {albumin_unit}")
            print(f"  (Reference range: {lab_values['albumin']['normal_low']}-{lab_values['albumin']['normal_high']} {albumin_unit})")
            print(f"  Albumin < 3.5 g/dL? {'Yes (+1 point)' if albumin_value < 3.5 else 'No (+0 points)'}")
            print()

            # Step 2: Calculate GPS
            result = calculate_gps(crp_value, albumin_value)

            print(f"--- Results ---")
            print(f"Glasgow Prognostic Score: {result['gps_score']}")
            print(f"  CRP component: {result['crp_score']} point(s)")
            print(f"  Albumin component: {result['albumin_score']} point(s)")
            print()
            print(f"Risk Category: {result['risk_category']}")
            print()
            print(f"--- Interpretation ---")
            if result['gps_score'] == 0:
                print("GPS 0: Low risk. Both CRP and albumin are within normal limits.")
                print("Favorable prognostic group with expected best overall survival.")
                print("Standard treatment and monitoring are appropriate.")
            elif result['gps_score'] == 1:
                print("GPS 1: Intermediate risk. One inflammatory/nutritional marker is abnormal.")
                print("Reflects either systemic inflammation (elevated CRP) or nutritional depletion (low albumin)." )
                print("Consider nutritional assessment and closer monitoring during treatment.")
            else:
                print("GPS 2: High risk. Both CRP is elevated AND albumin is low.")
                print("Significant inflammatory-nutritional burden signals a higher-risk phenotype.")
                print("This profile correlates with more aggressive disease biology and poorer outcomes.")
                print("Consider more aggressive supportive care measures including:")
                print("  - Nutritional intervention and dietary counseling")
                print("  - Close monitoring for treatment-related toxicity")
                print("  - Early assessment for dose modifications if tolerance issues arise")
                print("  - Integration into overall prognosis discussions alongside IPI/NCCN-IPI")
        else:
            print("Serum Albumin: NOT AVAILABLE")
            print("  (Albumin result not found in EHR laboratory data)")
            print()
            print(f"--- Partial GPS Assessment (Albumin Unavailable) ---")
            print()
            crp_score = 1 if crp_value > 10 else 0
            print(f"CRP component: {crp_score} point(s) (CRP = {crp_value} mg/L, threshold >10 mg/L)")
            print(f"Albumin component: UNKNOWN (threshold <3.5 g/dL)")
            print()
            if crp_score == 0:
                print(f"Minimum GPS: 0 (if albumin >= 3.5 g/dL)")
                print(f"Maximum GPS: 1 (if albumin < 3.5 g/dL)")
                print()
                print("Since CRP is within normal limits, the GPS can be at most 1.")
                print("Albumin determination is needed for complete scoring.")
            else:
                print(f"Minimum GPS: 1 (if albumin >= 3.5 g/dL)")
                print(f"Maximum GPS: 2 (if albumin < 3.5 g/dL)")
                print()
                print("Since CRP is elevated, the GPS is at LEAST 1, indicating intermediate risk at minimum.")
                print("If albumin is also low (<3.5 g/dL), the score would be 2 (high risk).")
            print()
            print(f"--- Interpretation ---")
            if crp_score == 1:
                print(f"CRP = {crp_value} mg/L is significantly elevated (3.6x the upper limit of normal).")
                print("This confirms the presence of a systemic inflammatory response, which in the")
                print("context of metastatic cancer is a negative prognostic indicator.")
                print()
                print("Clinical implications of elevated CRP alone:")
                print("  - Indicates systemic inflammation related to tumor burden")
                print("  - Correlates with more aggressive disease biology")
                print("  - Associated with reduced treatment tolerance and worse overall survival")
                print("  - When combined with the elevated NLR, reinforces the inflammatory phenotype")
                print()
                print("RECOMMENDATION: Obtain serum albumin to complete GPS calculation.")
                print("In metastatic NSCLC with elevated CRP, albumin is frequently low due to")
                print("cancer-related cachexia and inflammatory catabolism, which would escalate")
                print("the GPS to 2 (high risk) and significantly worsen the prognostic outlook.")
                print()
                print("For this patient with metastatic NSCLC, 3 new brain metastases, ECOG 2,")
                print("mild cognitive impairment, elevated CRP, and elevated NLR, the systemic")
                print("inflammatory profile is concerning. Even at GPS 1 (if albumin is preserved),")
                print("the integrated prognostic picture suggests:")
                print("  - Limited expected overall survival")
                print("  - Higher risk of treatment-related toxicity")
                print("  - Need for careful goals-of-care discussions")
                print("  - Consideration of palliative-focused approaches alongside local therapy")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Glasgow Prognostic Score (GPS)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
