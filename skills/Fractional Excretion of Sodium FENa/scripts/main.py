import argparse
import sys
import psycopg2


def get_lab_value(cursor, patient_id, test_item_name):
    """Query the most recent lab value for a given test item."""
    query = """
        SELECT test_result, unit, report_time
        FROM laboratory_result
        WHERE patient_id = %s
          AND test_item_name = %s
        ORDER BY report_time DESC
        LIMIT 1
    """
    cursor.execute(query, (patient_id, test_item_name))
    row = cursor.fetchone()
    if row:
        return float(row[0]), row[1], row[2]
    return None, None, None


def main(patient_id):
    DB_DSN = "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    conn = psycopg2.connect(DB_DSN)
    cursor = conn.cursor()

    try:
        # Fetch required lab values
        urine_na, una_unit, una_time = get_lab_value(cursor, patient_id, "Urine Sodium")
        urine_cr, ucr_unit, ucr_time = get_lab_value(cursor, patient_id, "Urine Creatinine")
        serum_na, sna_unit, sna_time = get_lab_value(cursor, patient_id, "Sodium")
        serum_cr, scr_unit, scr_time = get_lab_value(cursor, patient_id, "Creatinine")

        # Validate all values were found
        missing = []
        if urine_na is None:
            missing.append("Urine Sodium")
        if urine_cr is None:
            missing.append("Urine Creatinine")
        if serum_na is None:
            missing.append("Serum Sodium")
        if serum_cr is None:
            missing.append("Serum Creatinine")

        if missing:
            print(f"ERROR: Missing required lab values: {', '.join(missing)}")
            sys.exit(1)

        # Calculate FENa
        # FENa (%) = (Urine_Na × Serum_Cr) / (Serum_Na × Urine_Cr) × 100
        fena = (urine_na * serum_cr) / (serum_na * urine_cr) * 100

        # Print results
        print("=" * 60)
        print("Fractional Excretion of Sodium (FENa) Calculation")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Input Values:")
        print(f"  Urine Sodium:     {urine_na} {una_unit}  (reported: {una_time})")
        print(f"  Urine Creatinine: {urine_cr} {ucr_unit}  (reported: {ucr_time})")
        print(f"  Serum Sodium:     {serum_na} {sna_unit}  (reported: {sna_time})")
        print(f"  Serum Creatinine: {serum_cr} {scr_unit}  (reported: {scr_time})")
        print()
        print("Calculation:")
        print(f"  FENa = (Urine_Na × Serum_Cr) / (Serum_Na × Urine_Cr) × 100")
        print(f"  FENa = ({urine_na} × {serum_cr}) / ({serum_na} × {urine_cr}) × 100")
        numerator = urine_na * serum_cr
        denominator = serum_na * urine_cr
        print(f"  FENa = {numerator:.1f} / {denominator:.1f} × 100")
        print(f"  FENa = {fena:.2f}%")
        print()
        print("Interpretation:")
        if fena < 1:
            print(f"  FENa < 1%: Suggests PRERENAL azotemia.")
            print("  Kidneys are appropriately conserving sodium in response to hypoperfusion.")
            print("  Volume resuscitation is likely to improve renal function.")
        elif fena > 2:
            print(f"  FENa > 2%: Suggests INTRINSIC renal failure / Acute Tubular Necrosis (ATN).")
            print("  Tubular damage has impaired sodium reabsorption, causing sodium wasting.")
            print("  Fluid resuscitation alone is unlikely to reverse the injury.")
        else:
            print(f"  FENa 1-2%: INDETERMINATE zone.")
            print("  Can be seen in either prerenal or intrinsic causes.")
            print("  Consider clinical context, prior IV fluids, and other diagnostic findings.")
        print()
        print("Important Caveats:")
        print("  - FENa may be unreliable if patient has received diuretics or significant IV fluids.")
        print("  - In patients on diuretics, consider Fractional Excretion of Urea (FEUrea) instead.")
        print("  - Chronic kidney disease can elevate baseline FENa.")
        print("=" * 60)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Fractional Excretion of Sodium (FENa)")
    parser.add_argument("--patient_id", required=True, help="Patient ID to calculate FENa for")
    args = parser.parse_args()
    main(args.patient_id)
