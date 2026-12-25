#!/usr/bin/env python3
"""
Anion Gap Calculator

Calculates serum anion gap with optional albumin correction and delta ratio analysis.
Useful for evaluating metabolic acidosis etiology and severity, particularly in
tumor lysis syndrome, lactic acidosis, DKA, and renal failure.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def fetch_lab_values(patient_id: str, manager: MCPManager) -> dict:
    """Fetch sodium, chloride, bicarbonate, and albumin from the EHR database."""

    # Query for electrolytes
    lab_query = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name IN ('Sodium', 'Chloride', 'Bicarbonate', 'Bicarbonate (serum)', 'Bicarbonate (CO2)', 'Bicarbonate (HCO3-)', 'Bicarbonate (HCO3)', 'CO2 (Bicarbonate)', 'HCO3-', 'HCO3 (serum)', 'HCO3- (arterial)', 'HCO3- (calculated)', 'Bicarbonate (Calculated)', 'Bicarbonate (Total CO2)', 'Carbon Dioxide (Bicarbonate)', 'CO2', 'Total CO2', 'Potassium', 'Albumin')
    ORDER BY report_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Parse results
    labs = {"sodium": None, "chloride": None, "bicarbonate": None, "potassium": None, "albumin": None}

    if isinstance(result, str):
        parsed = json.loads(result)
    elif isinstance(result, (dict, list)):
        parsed = result
    else:
        parsed = []

    # Handle nested structure: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if "result" in parsed[0]:
            rows = parsed[0]["result"]
        else:
            rows = parsed
    elif isinstance(parsed, dict) and "result" in parsed:
        rows = parsed["result"]
    else:
        rows = parsed if isinstance(parsed, list) else []

    # Collect the most recent value for each analyte
    seen = set()
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                name = row.get("test_item_name", "")
                val_str = row.get("test_result", "")
                try:
                    val = float(val_str)
                except (ValueError, TypeError):
                    continue

                if name == "Sodium" and "sodium" not in seen:
                    labs["sodium"] = val
                    seen.add("sodium")
                elif name == "Chloride" and "chloride" not in seen:
                    labs["chloride"] = val
                    seen.add("chloride")
                elif name in ("Bicarbonate", "Bicarbonate (CO2)", "Bicarbonate (serum)", "Bicarbonate (HCO3-)", "Bicarbonate (HCO3)", "CO2 (Bicarbonate)", "HCO3-", "HCO3 (serum)", "HCO3- (arterial)", "HCO3- (calculated)", "Bicarbonate (Calculated)", "Bicarbonate (Total CO2)", "Carbon Dioxide (Bicarbonate)", "CO2", "Total CO2") and "bicarbonate" not in seen:
                    labs["bicarbonate"] = val
                    seen.add("bicarbonate")
                elif name == "Potassium" and "potassium" not in seen:
                    labs["potassium"] = val
                    seen.add("potassium")
                elif name == "Albumin" and "albumin" not in seen:
                    labs["albumin"] = val
                    seen.add("albumin")

    return labs


def calculate_anion_gap(sodium: float, chloride: float, bicarbonate: float,
                        albumin: float = None) -> dict:
    """
    Calculate anion gap and derived parameters.

    Parameters:
        sodium: Serum sodium in mEq/L
        chloride: Serum chloride in mEq/L
        bicarbonate: Serum bicarbonate in mEq/L
        albumin: Serum albumin in g/dL (optional)

    Returns:
        Dictionary with anion_gap, corrected_anion_gap, delta_ratio, and interpretations
    """
    # Standard anion gap
    anion_gap = sodium - (chloride + bicarbonate)

    # Albumin-corrected anion gap
    corrected_anion_gap = None
    if albumin is not None:
        corrected_anion_gap = anion_gap + 2.5 * (4.0 - albumin)

    # Delta ratio
    normal_ag = 12
    normal_hco3 = 24
    delta_ag = anion_gap - normal_ag
    delta_hco3 = normal_hco3 - bicarbonate
    delta_ratio = None
    delta_interpretation = None

    if delta_hco3 != 0:
        delta_ratio = delta_ag / delta_hco3
        if delta_ratio < 1:
            delta_interpretation = "Concurrent NAGMA (non-anion gap metabolic acidosis)"
        elif delta_ratio <= 2:
            delta_interpretation = "Pure high anion gap metabolic acidosis"
        else:
            delta_interpretation = "Concurrent metabolic alkalosis or pre-existing respiratory acidosis"

    # Interpretation of AG
    if anion_gap > 12:
        ag_interpretation = "ELEVATED - High anion gap metabolic acidosis (HAGMA)"
    elif anion_gap >= 8:
        ag_interpretation = "Normal anion gap"
    else:
        ag_interpretation = "Low anion gap - consider hypoalbuminemia, paraproteinemia, etc."

    return {
        "anion_gap": anion_gap,
        "corrected_anion_gap": corrected_anion_gap,
        "delta_ag": delta_ag,
        "delta_hco3": delta_hco3,
        "delta_ratio": round(delta_ratio, 2) if delta_ratio is not None else None,
        "ag_interpretation": ag_interpretation,
        "delta_interpretation": delta_interpretation,
    }


async def main():
    parser = argparse.ArgumentParser(description="Anion Gap Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch lab values
        labs = await fetch_lab_values(patient_id, manager)

        sodium = labs.get("sodium")
        chloride = labs.get("chloride")
        bicarbonate = labs.get("bicarbonate")
        albumin = labs.get("albumin")
        potassium = labs.get("potassium")

        # Validate required values
        missing = []
        if sodium is None:
            missing.append("Sodium")
        if chloride is None:
            missing.append("Chloride")
        if bicarbonate is None:
            missing.append("Bicarbonate")

        if missing:
            print(f"ERROR: Missing required lab values: {', '.join(missing)}")
            print("Cannot calculate anion gap.")
            sys.exit(1)

        sep = "=" * 50
        print(sep)
        print("ANION GAP CALCULATION")
        print(sep)
        print()
        print(f"Patient ID: {patient_id}")
        print()
        print("Input Values:")
        print(f"  Sodium (Na⁺):      {sodium} mEq/L")
        print(f"  Chloride (Cl⁻):    {chloride} mEq/L")
        print(f"  Bicarbonate (HCO₃⁻): {bicarbonate} mEq/L")
        if potassium is not None:
            print(f"  Potassium (K⁺):    {potassium} mEq/L")
        if albumin is not None:
            print(f"  Albumin:           {albumin} g/dL")
        print()

        # Calculate
        results = calculate_anion_gap(sodium, chloride, bicarbonate, albumin)

        print("Results:")
        print(f"  Anion Gap = {sodium} - ({chloride} + {bicarbonate}) = {results['anion_gap']} mEq/L")
        print(f"  Normal range: 8-12 mEq/L")
        print(f"  Interpretation: {results['ag_interpretation']}")
        print()

        if results['corrected_anion_gap'] is not None:
            print(f"  Albumin-Corrected AG = {results['anion_gap']} + 2.5 × (4.0 - {albumin})")
            print(f"                       = {results['anion_gap']} + {2.5 * (4.0 - albumin):.1f}")
            print(f"                       = {results['corrected_anion_gap']:.1f} mEq/L")
            print()

        if results['delta_ratio'] is not None:
            print(f"  Delta Ratio (ΔAG/ΔHCO₃):")
            print(f"    ΔAG  = {results['anion_gap']} - 12 = {results['delta_ag']}")
            print(f"    ΔHCO₃ = 24 - {bicarbonate} = {results['delta_hco3']}")
            print(f"    Ratio = {results['delta_ag']}/{results['delta_hco3']} = {results['delta_ratio']}")
            print(f"    Interpretation: {results['delta_interpretation']}")
            print()

        print(sep)
        print("Clinical Significance:")
        if results['anion_gap'] > 12:
            print("  Elevated AG indicates high anion gap metabolic acidosis (HAGMA).")
            print("  Common causes (MUDPILES):")
            print("    M - Methanol       (toxic alcohol, causing blindness)")
            print("    U - Uremia         (renal failure)")
            print("    D - DKA            (diabetic ketoacidosis)")
            print("    P - Propylene glycol (IV solvent toxicity)")
            print("    I - Isoniazid/Iron  (toxic ingestions)")
            print("    L - Lactic acidosis (sepsis, shock, hypoxia)")
            print("    E - Ethylene glycol (toxic alcohol, causing oxalate crystals)")
            print("    S - Salicylates     (aspirin overdose)")
            if results['anion_gap'] >= 25:
                print()
                print("  Markedly elevated AG (>=25) is highly suggestive of toxic")
                print("  alcohol ingestion (methanol or ethylene glycol), especially")
                print("  when accompanied by Kussmaul respirations and altered mental")
                print("  status. Consider checking osmol gap and toxicology screen.")
            if results['delta_ratio'] is not None and results['delta_ratio'] > 2:
                print()
                print("  Delta ratio >2 suggests concurrent metabolic alkalosis,")
                print("  which can occur with vomiting (e.g., toxic ingestion).")
        elif results['anion_gap'] >= 8:
            print("  Normal AG. If metabolic acidosis is present, consider")
            print("  non-anion gap (hyperchloremic) causes: diarrhea, RTA,")
            print("  saline resuscitation, ureteral diversion.")
        else:
            print("  Low AG - consider hypoalbuminemia, paraproteinemia,")
            print("  hypercalcemia, hypermagnesemia, or lithium toxicity.")
        print(sep)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
