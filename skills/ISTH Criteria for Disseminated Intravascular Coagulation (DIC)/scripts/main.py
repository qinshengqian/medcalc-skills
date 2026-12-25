#!/usr/bin/env python3
"""
ISTH Criteria for Disseminated Intravascular Coagulation (DIC) Score Calculator

Calculates the ISTH DIC score based on:
- Platelet count
- D-dimer level
- Prothrombin time (PT) prolongation
- Fibrinogen level

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import os
import re
import psycopg2


def fetch_lab_results(patient_id):
    """Fetch DIC-relevant lab results from the EHR database using direct DB connection."""
    query = """
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
    FROM laboratory_result
    WHERE patient_id = %s
      AND (
        test_item_name ILIKE '%%platelet%%'
        OR test_item_name ILIKE '%%Prothrombin time%%'
        OR test_item_name ILIKE '%%PT%%'
        OR test_item_name ILIKE '%%INR%%'
        OR test_item_name ILIKE '%%fibrinogen%%'
        OR test_item_name ILIKE '%%D-dimer%%'
      )
      AND is_valid = true
    ORDER BY report_time DESC
    """

    db_dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )

    conn = psycopg2.connect(db_dsn)
    cur = conn.cursor()
    cur.execute(query, (patient_id,))
    rows = cur.fetchall()
    cur.close()
    conn.close()

    return rows


def parse_lab_results(rows):
    """Parse raw lab result rows into a structured dictionary.
    Takes the most recent result for each test item."""
    labs = {
        'platelet_count': None,
        'platelet_unit': None,
        'pt_seconds': None,
        'pt_upper_normal': None,
        'inr': None,
        'fibrinogen': None,
        'fibrinogen_unit': None,
        'd_dimer': None,
        'd_dimer_unit': None,
        'd_dimer_upper_normal': None,
        'inr_normal_high': None,
    }

    for row in rows:
        test_name = row[0].lower() if row[0] else ''
        test_result = row[1]
        unit = row[2] if len(row) > 2 else ''
        normal_low = row[3] if len(row) > 3 else None
        normal_high = row[4] if len(row) > 4 else None

        # Try to parse numeric value
        value = None
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            # Handle non-numeric PT results like 'Prolonged (+7.5 s above ULN)'
            if 'prothrombin time' in test_name and test_result:
                prolong_match = re.search(r'\+([\d.]+)\s*s', str(test_result))
                if prolong_match:
                    prolongation = float(prolong_match.group(1))
                    if normal_high is not None:
                        value = float(normal_high) + prolongation
                        labs['pt_prolongation_extracted'] = prolongation

        if value is None:
            continue

        # Use the most recent result for each test (rows ordered by report_time DESC)
        if 'platelet' in test_name:
            if labs['platelet_count'] is None:
                # Convert 10^3/uL to x10^9/L (1 10^3/uL = 1 x10^9/L)
                labs['platelet_count'] = value
                labs['platelet_unit'] = 'x10^9/L'
        elif 'prothrombin time' in test_name or test_name.strip() == 'pt':
            if labs['pt_seconds'] is None:
                labs['pt_seconds'] = value
                if normal_high is not None:
                    labs['pt_upper_normal'] = float(normal_high)
        elif test_name == 'inr':
            if labs['inr'] is None:
                labs['inr'] = value
                if normal_high is not None:
                    labs['inr_normal_high'] = float(normal_high)
        elif 'fibrinogen' in test_name:
            if labs['fibrinogen'] is None:
                # Convert g/L to mg/dL if needed (1 g/L = 100 mg/dL)
                if unit and 'g/L' in unit and 'mg' not in unit.lower():
                    value = value * 100  # g/L to mg/dL
                    unit = 'mg/dL'
                labs['fibrinogen'] = value
                labs['fibrinogen_unit'] = unit
        elif 'd-dimer' in test_name:
            if labs['d_dimer'] is None:
                # Normalize D-dimer units: ug/mL = mg/L, so no conversion needed
                # but update unit label for consistency
                labs['d_dimer'] = value
                if unit and 'ug/mL' in unit:
                    labs['d_dimer_unit'] = 'mg/L FEU'
                else:
                    labs['d_dimer_unit'] = unit
                if normal_high is not None and normal_high > 0:
                    # Normalize ULN: if ULN is in ug/mL, convert to mg/L (1:1)
                    labs['d_dimer_upper_normal'] = float(normal_high)

    return labs


def calculate_isth_dic_score(labs):
    """
    Calculate the ISTH DIC Score.

    Returns a dictionary with individual scores, total score, and interpretation.
    """
    platelet_count = labs['platelet_count']
    d_dimer = labs['d_dimer']
    d_dimer_upper_normal = labs.get('d_dimer_upper_normal', 0.5)
    pt_seconds = labs['pt_seconds']
    pt_upper_normal = labs.get('pt_upper_normal', 13.0)
    fibrinogen = labs['fibrinogen']

    # Derive PT from INR if PT not directly available
    # INR = (PT / PT_normal)^ISI, assuming ISI ≈ 1.0 => PT = INR × PT_normal
    if pt_seconds is None and labs.get('inr') is not None:
        pt_normal_default = 12.0  # standard normal PT in seconds
        pt_seconds = labs['inr'] * pt_normal_default
        pt_upper_normal = pt_normal_default
        labs['pt_seconds'] = pt_seconds
        labs['pt_upper_normal'] = pt_upper_normal
        labs['pt_derived_from_inr'] = True

    # Derive PT from INR if PT is not directly available
    inr = labs.get('inr')
    pt_derived = False
    pt_derived_reason = ""

    if pt_seconds is None and inr is not None:
        # INR = PT_patient / PT_normal => PT_patient = INR * PT_normal
        # Use the INR normal_high as the reference PT normal if available,
        # otherwise default to 12.0 seconds
        pt_normal_for_inr = 12.0  # standard PT normal mean
        if pt_upper_normal is not None:
            pt_normal_for_inr = pt_upper_normal
        elif labs.get('inr_normal_high') is not None:
            # Infer PT normal from INR normal_high ratio
            # INR normal range upper limit is typically 1.1,
            # corresponding to PT at upper normal limit
            pt_normal_for_inr = 12.0

        pt_seconds = inr * pt_normal_for_inr
        pt_derived = True
        pt_derived_reason = f"PT derived from INR: {inr} × {pt_normal_for_inr}s = {pt_seconds:.1f}s"

    # Check for missing values
    missing = []
    if platelet_count is None:
        missing.append("Platelet count")
    if d_dimer is None:
        missing.append("D-dimer")
    if pt_seconds is None:
        missing.append("Prothrombin time")
    if fibrinogen is None:
        missing.append("Fibrinogen")

    if missing:
        return {
            'error': f"Missing required lab values: {', '.join(missing)}",
            'missing': missing
        }

    # Default normal ranges if not available
    if pt_upper_normal is None:
        pt_upper_normal = 13.0
    if d_dimer_upper_normal is None or d_dimer_upper_normal == 0:
        d_dimer_upper_normal = 0.5

    # 1. Platelet count score
    if platelet_count >= 100:
        platelet_score = 0
        platelet_reason = f">=100 x10^9/L -> 0 points"
    elif platelet_count >= 50:
        platelet_score = 1
        platelet_reason = f"50-100 x10^9/L -> 1 point"
    else:
        platelet_score = 2
        platelet_reason = f"<50 x10^9/L -> 2 points"

    # 2. D-dimer (fibrin-related marker) score
    d_dimer_ratio = d_dimer / d_dimer_upper_normal
    if d_dimer_ratio < 1:
        d_dimer_score = 0
        d_dimer_reason = f"No increase (<1x ULN, ratio={d_dimer_ratio:.1f}) -> 0 points"
    elif d_dimer_ratio <= 5:
        d_dimer_score = 2
        d_dimer_reason = f"Moderate increase (1-5x ULN, ratio={d_dimer_ratio:.1f}) -> 2 points"
    else:
        d_dimer_score = 3
        d_dimer_reason = f"Strong increase (>5x ULN, ratio={d_dimer_ratio:.1f}) -> 3 points"

    # 3. PT prolongation score
    pt_prolongation = pt_seconds - pt_upper_normal
    if pt_prolongation < 3:
        pt_score = 0
        pt_reason = f"Prolongation <3s ({pt_prolongation:.1f}s above ULN) -> 0 points"
    elif pt_prolongation <= 6:
        pt_score = 1
        pt_reason = f"Prolongation 3-6s ({pt_prolongation:.1f}s above ULN) -> 1 point"
    else:
        pt_score = 2
        pt_reason = f"Prolongation >6s ({pt_prolongation:.1f}s above ULN) -> 2 points"

    # 4. Fibrinogen score
    if fibrinogen > 100:
        fibrinogen_score = 0
        fibrinogen_reason = f">100 mg/dL -> 0 points"
    else:
        fibrinogen_score = 1
        fibrinogen_reason = f"<=100 mg/dL -> 1 point"

    # 5. Total score
    total_score = platelet_score + d_dimer_score + pt_score + fibrinogen_score

    if total_score >= 5:
        interpretation = "Overt DIC (score >= 5): Compatible with disseminated intravascular coagulation. Aggressive management including treatment of underlying cause and hemostatic support is warranted."
    else:
        interpretation = "Not suggestive of overt DIC (score < 5): May indicate non-overt DIC or alternative diagnosis. Repeat monitoring in 1-2 days may be warranted."

    return {
        'platelet_score': platelet_score,
        'platelet_reason': platelet_reason,
        'd_dimer_score': d_dimer_score,
        'd_dimer_reason': d_dimer_reason,
        'pt_score': pt_score,
        'pt_reason': pt_reason,
        'fibrinogen_score': fibrinogen_score,
        'fibrinogen_reason': fibrinogen_reason,
        'total_score': total_score,
        'interpretation': interpretation,
        'pt_derived': pt_derived,
        'pt_derived_reason': pt_derived_reason,
        'details': {
            'platelet_count': platelet_count,
            'platelet_unit': 'x10^9/L',
            'd_dimer': d_dimer,
            'd_dimer_unit': labs.get('d_dimer_unit', 'mg/L FEU'),
            'd_dimer_upper_normal': d_dimer_upper_normal,
            'd_dimer_ratio': round(d_dimer_ratio, 1),
            'pt_seconds': round(pt_seconds, 1),
            'pt_upper_normal': pt_upper_normal,
            'pt_prolongation': round(pt_prolongation, 1),
            'fibrinogen': fibrinogen,
            'fibrinogen_unit': 'mg/dL',
        }
    }


def main():
    parser = argparse.ArgumentParser(description="ISTH DIC Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch lab results from database
    rows = fetch_lab_results(patient_id)

    # Parse lab results
    labs = parse_lab_results(rows)

    # Calculate ISTH DIC score
    result = calculate_isth_dic_score(labs)

    # Output results
    print("=" * 70)
    print("ISTH DISSEMINATED INTRAVASCULAR COAGULATION (DIC) SCORE")
    print("=" * 70)
    print(f"\nPatient ID: {patient_id}")

    if 'error' in result:
        print(f"\nERROR: {result['error']}")
        print("=" * 70)
        return

    d = result['details']
    print(f"\n--- Laboratory Values ---")
    print(f"  Platelet count:       {d['platelet_count']} x10^9/L")
    print(f"  D-dimer:              {d['d_dimer']} {d['d_dimer_unit']} (ULN: {d['d_dimer_upper_normal']}, ratio: {d['d_dimer_ratio']}x)")
    if result.get('pt_derived'):
        print(f"  Prothrombin time:     {d['pt_seconds']} s (DERIVED: {result['pt_derived_reason']}) (ULN: {d['pt_upper_normal']}, prolongation: {d['pt_prolongation']} s)")
    else:
        print(f"  Prothrombin time:     {d['pt_seconds']} s (ULN: {d['pt_upper_normal']}, prolongation: {d['pt_prolongation']} s)")
    print(f"  Fibrinogen:           {d['fibrinogen']} mg/dL")
    print(f"\n--- Scoring Breakdown ---")
    print(f"  1. Platelet count:    {result['platelet_reason']}")
    print(f"  2. Fibrin marker:     {result['d_dimer_reason']}")
    print(f"  3. PT prolongation:   {result['pt_reason']}")
    print(f"  4. Fibrinogen:        {result['fibrinogen_reason']}")
    print(f"\n--- Total Score ---")
    print(f"  Total ISTH DIC Score: {result['total_score']} / 8")
    print(f"  Interpretation:       {result['interpretation']}")
    print("=" * 70)

    # JSON output for programmatic use
    json_result = {
        "patient_id": patient_id,
        "lab_values": result['details'],
        "pt_derived_from_inr": result.get('pt_derived', False),
        "pt_derived_reason": result.get('pt_derived_reason', ''),
        "scores": {
            "platelet_score": result['platelet_score'],
            "d_dimer_score": result['d_dimer_score'],
            "pt_score": result['pt_score'],
            "fibrinogen_score": result['fibrinogen_score'],
            "total_score": result['total_score']
        },
        "interpretation": result['interpretation']
    }
    print(f"\nJSON Output:\n{json.dumps(json_result, indent=2)}")


if __name__ == "__main__":
    main()
