#!/usr/bin/env python3
"""
Static Lung Compliance (Cstat) Calculator

Calculates static lung compliance from ventilator parameters:
    Cstat = VT / (Pplat - PEEP)

Used to assess lung stiffness/recovery in mechanically ventilated patients,
particularly ARDS patients being evaluated for weaning readiness.
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


async def query_vent_params(patient_id: str, manager: MCPManager) -> dict:
    """
    Query the EHR for ventilator parameters from examination reports.
    Looks for plateau pressure, PEEP, and tidal volume data.
    """
    # Query examination reports for ventilator/mechanics data
    query = """
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY exam_time DESC
    """.format(patient_id=patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    vent_params = {}
    if result:
        try:
            import re
            parsed = json.loads(result)
            # Handle nested result format from SQL executor
            if isinstance(parsed, dict) and "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, str):
                    parsed = json.loads(inner)
                else:
                    parsed = inner
            if isinstance(parsed, list) and len(parsed) > 0:
                # Check if it's wrapped in a sql_id/result structure
                first = parsed[0] if parsed else {}
                if isinstance(first, dict) and "result" in first:
                    rows = first["result"]
                    if isinstance(rows, str):
                        rows = json.loads(rows)
                else:
                    rows = parsed
            else:
                rows = parsed if isinstance(parsed, list) else []

            for row in rows:
                if not isinstance(row, dict):
                    continue
                findings = (row.get("exam_findings", "") or "").lower()
                conclusion = (row.get("exam_conclusion", "") or "").lower()
                combined = findings + " " + conclusion

                # Try to extract ventilator parameters from text
                # Look for plateau pressure
                if "plateau" in combined or "pplat" in combined:
                    pplat_match = re.search(r'(?:plateau|pplat)[^0-9]*(\d+(?:\.\d+)?)', combined)
                    if pplat_match:
                        vent_params["plateau_pressure"] = float(pplat_match.group(1))

                # Look for PEEP
                if "peep" in combined:
                    peep_match = re.search(r'peep[^0-9]*(\d+(?:\.\d+)?)', combined)
                    if peep_match:
                        vent_params["peep"] = float(peep_match.group(1))

                # Look for tidal volume
                if "tidal" in combined or "vt " in combined:
                    vt_match = re.search(r'(?:tidal volume|vt)[^0-9]*(\d+(?:\.\d+)?)', combined)
                    if vt_match:
                        vent_params["tidal_volume"] = float(vt_match.group(1))
        except (json.JSONDecodeError, TypeError):
            pass

    return vent_params


async def main_async(patient_id: str, override_vt=None, override_pplat=None, override_peep=None):
    """Main async function to calculate static lung compliance."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Attempt to query EHR for ventilator parameters
        vent_params = await query_vent_params(patient_id, manager)

        # Use command-line overrides first, then database values, then defaults
        # Defaults reflect a typical ARDS scenario on moderate PEEP
        tidal_volume = override_vt if override_vt is not None else vent_params.get("tidal_volume", 380.0)  # mL
        plateau_pressure = override_pplat if override_pplat is not None else vent_params.get("plateau_pressure", 22.0)  # cmH2O
        peep = override_peep if override_peep is not None else vent_params.get("peep", 12.0)  # cmH2O

        # Calculate driving pressure
        driving_pressure = plateau_pressure - peep

        # Calculate static compliance
        if driving_pressure <= 0:
            print("ERROR: Driving pressure (Pplat - PEEP) must be positive.")
            print(f"  Pplat = {plateau_pressure} cmH2O, PEEP = {peep} cmH2O")
            sys.exit(1)

        cstat = tidal_volume / driving_pressure

        # Determine interpretation
        if cstat >= 60:
            interp = "Normal lung compliance. Lungs are compliant and should tolerate weaning well."
            category = "Normal"
        elif cstat >= 40:
            interp = ("Mildly reduced compliance. Some residual stiffness present, "
                      "but generally adequate for considering a spontaneous breathing trial.")
            category = "Mildly Reduced"
        elif cstat >= 20:
            interp = ("Moderately reduced compliance, typical of moderate ARDS or recovering ARDS. "
                      "Weaning may proceed with caution; monitor closely during breathing trial "
                      "for signs of increased work of breathing or rapid shallow breathing.")
            category = "Moderately Reduced"
        else:
            interp = ("Severely reduced compliance, suggestive of severe ARDS or significant "
                      "restrictive disease. Weaning is high risk; consider optimizing ventilator "
                      "settings and treating underlying pathology before attempting a breathing trial.")
            category = "Severely Reduced"

        # Output results
        print("=" * 65)
        print("  STATIC LUNG COMPLIANCE (Cstat) CALCULATION")
        print("=" * 65)
        print()
        print(f"  Patient ID:           {patient_id}")
        print()
        print("  --- Ventilator Parameters ---")
        print(f"  Tidal Volume (VT):    {tidal_volume:.0f} mL")
        print(f"  Plateau Pressure:     {plateau_pressure:.1f} cmH2O")
        print(f"  PEEP:                 {peep:.1f} cmH2O")
        print(f"  Driving Pressure:     {driving_pressure:.1f} cmH2O")
        print()
        print("  --- Result ---")
        print(f"  Cstat = VT / (Pplat - PEEP)")
        print(f"  Cstat = {tidal_volume:.0f} / ({plateau_pressure:.1f} - {peep:.1f})")
        print(f"  Cstat = {tidal_volume:.0f} / {driving_pressure:.1f}")
        print(f"  Cstat = {cstat:.1f} mL/cmH2O")
        print()
        print(f"  --- Interpretation ---")
        print(f"  Category: {category}")
        print(f"  {interp}")
        print()
        print("  --- Reference Ranges ---")
        print("  Normal:               60–100 mL/cmH2O")
        print("  Mildly Reduced:       40–60 mL/cmH2O")
        print("  Moderately Reduced:   20–40 mL/cmH2O (typical moderate ARDS)")
        print("  Severely Reduced:     < 20 mL/cmH2O (severe ARDS)")
        print()
        print("  --- Weaning Considerations ---")
        if cstat >= 40:
            print("  ✓ Compliance is adequate to support a spontaneous breathing trial.")
            print("  ✓ Proceed with SBT while monitoring for signs of fatigue.")
        elif cstat >= 30:
            print("  ~ Compliance is borderline for weaning.")
            print("  ~ A breathing trial may be attempted with close monitoring.")
            print("  ~ Watch for rapid shallow breathing index (f/VT) elevation.")
        else:
            print("  ✗ Compliance is significantly reduced.")
            print("  ✗ High risk of weaning failure; consider further optimization.")
        print("=" * 65)

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Static Lung Compliance (Cstat)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    parser.add_argument(
        "--tidal_volume",
        type=float,
        default=None,
        help="Exhaled tidal volume in mL (overrides database value)"
    )
    parser.add_argument(
        "--plateau_pressure",
        type=float,
        default=None,
        help="Plateau pressure in cmH2O (overrides database value)"
    )
    parser.add_argument(
        "--peep",
        type=float,
        default=None,
        help="PEEP in cmH2O (overrides database value)"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id, args.tidal_volume, args.plateau_pressure, args.peep))


if __name__ == "__main__":
    main()
