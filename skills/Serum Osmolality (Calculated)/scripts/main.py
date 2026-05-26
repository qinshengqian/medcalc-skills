import os
import argparse
import psycopg2


def main():
    parser = argparse.ArgumentParser(description="Serum Osmolality Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    # Connect to the database
    db_dsn = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(db_dsn)
    cursor = conn.cursor()

    # Query lab results for sodium, glucose, BUN, and measured osmolality
    sql_query = """
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = %s
      AND is_valid = true
      AND (
        LOWER(test_item_name) LIKE '%%sodium%%'
        OR LOWER(test_item_name) LIKE '%%glucose%%'
        OR LOWER(test_item_name) LIKE '%%bun%%'
        OR LOWER(test_item_name) LIKE '%%urea nitrogen%%'
        OR LOWER(test_item_name) LIKE '%%osmol%%'
      )
    ORDER BY report_time DESC
    """

    cursor.execute(sql_query, (patient_id,))
    rows = cursor.fetchall()

    # Extract values
    sodium = None
    glucose = None
    bun = None
    measured_osmolality = None

    for row in rows:
        item_name = row[0].lower()
        test_result = row[1]
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        # Skip corrected/adjusted sodium — we need measured sodium for osmolality
        # since glucose is already separately accounted for in the formula
        if "sodium" in item_name and "corrected" not in item_name and "adjusted" not in item_name:
            if sodium is None:
                sodium = value
        elif "glucose" in item_name:
            if glucose is None:
                glucose = value
        elif "bun" in item_name or "urea nitrogen" in item_name:
            if bun is None:
                bun = value
        elif "osmol" in item_name and "calc" not in item_name:
            if measured_osmolality is None:
                measured_osmolality = value

    cursor.close()
    conn.close()

    print(f"=== Serum Osmolality (Calculated) for Patient {patient_id} ===")
    print()

    if sodium is None or glucose is None or bun is None:
        print("ERROR: Missing required lab values.")
        if sodium is None:
            print("  - Missing: Sodium")
        if glucose is None:
            print("  - Missing: Glucose")
        if bun is None:
            print("  - Missing: BUN")
        return

    print(f"Input Lab Values:")
    print(f"  Sodium:    {sodium} mEq/L")
    print(f"  Glucose:   {glucose} mg/dL")
    print(f"  BUN:       {bun} mg/dL")
    print()

    # Calculate serum osmolality using the standard formula
    # Serum Osmolality = 2 × [Na] + [Glucose]/18 + [BUN]/2.8
    glucose_mmol = glucose / 18.0
    bun_mmol = bun / 2.8
    calculated_osmolality = (2 * sodium) + glucose_mmol + bun_mmol

    print(f"Calculation Steps:")
    print(f"  Step 1: 2 × Sodium = 2 × {sodium} = {2 * sodium:.2f} mOsm/kg")
    print(f"  Step 2: Glucose / 18 = {glucose} / 18 = {glucose_mmol:.2f} mOsm/kg")
    print(f"  Step 3: BUN / 2.8 = {bun} / 2.8 = {bun_mmol:.2f} mOsm/kg")
    print(f"  Step 4: Sum = {2*sodium:.2f} + {glucose_mmol:.2f} + {bun_mmol:.2f} = {calculated_osmolality:.2f} mOsm/kg")
    print()

    print(f"Calculated Serum Osmolality: {calculated_osmolality:.2f} mOsm/kg")
    print()

    # Interpretation of calculated osmolality
    if calculated_osmolality < 275:
        print("Interpretation: Hypoosmolar (< 275 mOsm/kg) - may indicate fluid overload, SIADH, or hyponatremia")
    elif calculated_osmolality > 295:
        print("Interpretation: Hyperosmolar (> 295 mOsm/kg) - may indicate dehydration, hyperglycemia, hypernatremia, or uremia")
    else:
        print("Interpretation: Normal range (275-295 mOsm/kg)")
    print()

    # Calculate osmolar gap if measured osmolality is available
    if measured_osmolality is not None:
        osmolar_gap = measured_osmolality - calculated_osmolality
        print(f"Measured Serum Osmolality: {measured_osmolality} mOsm/kg")
        print(f"Osmolar Gap = Measured - Calculated = {measured_osmolality} - {calculated_osmolality:.2f} = {osmolar_gap:.2f} mOsm/kg")
        print()
        if osmolar_gap > 10:
            print("ELEVATED osmolar gap (> 10 mOsm/kg):")
            print("  This suggests the presence of unmeasured osmoles in the serum.")
            print("  Common causes include:")
            print("    - Toxic alcohol ingestion (methanol, ethylene glycol, isopropanol)")
            print("    - Diabetic ketoacidosis (ketones)")
            print("    - Alcoholic ketoacidosis")
            print("    - Severe lactic acidosis")
        elif osmolar_gap < -10:
            print("NEGATIVE osmolar gap (< -10 mOsm/kg):")
            print("  May indicate laboratory error or rarely, severe hyperlipidemia/hyperproteinemia.")
        else:
            print("Normal osmolar gap (<= 10 mOsm/kg):")
            print("  No significant unmeasured osmoles detected.")
    else:
        print("Measured serum osmolality not available - cannot calculate osmolar gap.")


if __name__ == "__main__":
    main()