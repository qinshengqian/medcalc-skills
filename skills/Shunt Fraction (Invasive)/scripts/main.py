#!/usr/bin/env python3
"""
Shunt Fraction (Invasive) Calculator

Calculates the intrapulmonary shunt fraction (Qs/Qt) using invasive
hemodynamic data from a pulmonary artery catheter and co-oximetry.

Uses the classic shunt equation:
    Qs/Qt = (CcO2 - CaO2) / (CcO2 - CvO2)

Where:
    CcO2 = pulmonary end-capillary O2 content
    CaO2 = arterial O2 content
    CvO2 = mixed venous O2 content
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_rows(data):
    """Recursively extract data rows from nested MCP result structures."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return None
    if isinstance(data, dict):
        if "result" in data:
            return extract_rows(data["result"])
        return None
    if isinstance(data, list):
        if len(data) == 0:
            return []
        if isinstance(data[0], dict):
            if "test_item_name" in data[0] or "exam_item_name" in data[0] or "document_content" in data[0]:
                return data
            if "result" in data[0]:
                all_rows = []
                for entry in data:
                    if isinstance(entry, dict) and "result" in entry:
                        inner = entry["result"]
                        if isinstance(inner, list):
                            all_rows.extend(inner)
                        elif isinstance(inner, str):
                            try:
                                parsed = json.loads(inner)
                                if isinstance(parsed, list):
                                    all_rows.extend(parsed)
                            except json.JSONDecodeError:
                                pass
                return all_rows if all_rows else None
    return data


async def get_lab_data(patient_id: str, manager: MCPManager) -> dict:
    """Query laboratory results for ABG and oxygen saturation values."""

    # Use ILIKE for flexible matching of oxygen saturation items
    query = (
        "SELECT test_item_name, test_result, unit, comment, report_time "
        "FROM laboratory_result "
        "WHERE patient_id = '" + patient_id + "' "
        "AND (test_item_name ILIKE '%oxygen saturation%' "
        "  OR test_item_name ILIKE '%O2 saturation%' "
        "  OR test_item_name ILIKE '%SaO2%' "
        "  OR test_item_name ILIKE '%SvO2%' "
        "  OR test_item_name ILIKE '%ScvO2%' "
        "  OR test_item_name ILIKE '%SpvO2%' "
        "  OR test_item_name = 'PaO2' "
        "  OR test_item_name = 'PaCO2' "
        "  OR test_item_name = 'pH' "
        "  OR test_item_name = 'pH (arterial)' "
        "  OR test_item_name = 'HCO3-' "
        "  OR test_item_name = 'HCO3- (arterial)')"
    )

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = extract_rows(result)
    if rows is None:
        rows = []

    lab_data = {}
    for row in rows:
        if isinstance(row, dict) and "test_item_name" in row and "test_result" in row:
            try:
                lab_data[row["test_item_name"]] = float(row["test_result"])
            except (ValueError, TypeError):
                pass

    return lab_data


async def get_exam_data(patient_id: str, manager: MCPManager) -> dict:
    """Query examination reports for PA catheter and hemodynamic data."""

    query = (
        "SELECT exam_item_name, exam_findings, exam_conclusion "
        "FROM examination_report "
        "WHERE patient_id = '" + patient_id + "'"
    )

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = extract_rows(result)
    if rows is None:
        rows = []

    exam_data = {}
    for row in rows:
        if isinstance(row, dict):
            name = row.get("exam_item_name", "")
            findings = row.get("exam_findings", "")
            if "pulmonary artery" in name.lower() or "pa catheter" in name.lower():
                exam_data["pa_catheter_findings"] = findings
            if "breathing trial" in name.lower() or "oxygenation assessment" in name.lower():
                exam_data["sbt_findings"] = findings
            if "ventilator" in name.lower() or "mechanics" in name.lower():
                exam_data["vent_findings"] = findings

    return exam_data


async def get_admit_data(patient_id: str, manager: MCPManager) -> dict:
    """Query admission record for clinical context."""

    query = (
        "SELECT document_content, physical_examination, accessory_examination, present_illness "
        "FROM admission_record "
        "WHERE patient_id = '" + patient_id + "' "
        "LIMIT 1"
    )

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = extract_rows(result)
    if rows is None:
        rows = []

    admit_data = {}
    for row in rows:
        if isinstance(row, dict):
            admit_data["document_content"] = row.get("document_content", "")
            admit_data["physical_examination"] = row.get("physical_examination", "")
            admit_data["accessory_examination"] = row.get("accessory_examination", "")
            admit_data["present_illness"] = row.get("present_illness", "")

    return admit_data


def find_sat_value(lab_data: dict, keywords: list) -> float:
    """Find an oxygen saturation value from lab data using keyword matching."""
    for key, val in lab_data.items():
        key_lower = key.lower()
        for kw in keywords:
            if kw.lower() in key_lower:
                return val
    return None


def parse_all_data(lab_data: dict, exam_data: dict, admit_data: dict) -> dict:
    """Extract specific clinical values from all data sources."""

    # ABG values from laboratory results
    pH = lab_data.get("pH (arterial)", lab_data.get("pH", None))
    PaCO2 = lab_data.get("PaCO2", None)
    PaO2 = lab_data.get("PaO2", None)
    HCO3 = lab_data.get("HCO3- (arterial)", lab_data.get("HCO3-", None))

    # Oxygen saturations - use flexible keyword matching
    SaO2 = find_sat_value(lab_data, ["arterial O2 saturation", "arterial oxygen saturation", 
                                      "O2 saturation (arterial)", "oxygen saturation (arterial)",
                                      "Oxygen Saturation (SaO2)", "SaO2"])
    SvO2 = find_sat_value(lab_data, ["pulmonary arterial O2 saturation", "pulmonary arterial oxygen saturation", 
                                      "mixed venous oxygen saturation", "Mixed Venous O2 Saturation",
                                      "oxygen saturation (pulmonary arterial)", "SvO2"])
    SpvO2 = find_sat_value(lab_data, ["pulmonary venous (wedge) O2 saturation", 
                                      "pulmonary capillary (wedge) o2 saturation",
                                      "pulmonary venous oxygen saturation", 
                                      "oxygen saturation (pulmonary venous)",
                                      "Pulmonary Venous (Wedge) O2 Saturation",
                                      "SpvO2"])

    # Parse PA catheter exam findings for cardiac output and pulmonary venous sat
    CO = None
    pa_findings = exam_data.get("pa_catheter_findings", "")
    if pa_findings:
        co_match = re.search(r'cardiac output[^;]*?(\d+\.?\d*)\s*L/min', pa_findings, re.IGNORECASE)
        if co_match:
            CO = float(co_match.group(1))
        pv_match = re.search(r'pulmonary venous[^;]*?(\d+)%', pa_findings, re.IGNORECASE)
        if pv_match:
            SpvO2 = float(pv_match.group(1))

    # Parse FiO2 from multiple sources
    FiO2 = None

    # First check ventilator findings
    vent_findings = exam_data.get("vent_findings", "")
    if vent_findings:
        fio2_match = re.search(r'FiO2\s*(\d+\.?\d*)', vent_findings, re.IGNORECASE)
        if fio2_match:
            fio2_val = float(fio2_match.group(1))
            FiO2 = fio2_val / 100.0 if fio2_val > 1 else fio2_val

    # Then check SBT findings
    if FiO2 is None:
        sbt_findings = exam_data.get("sbt_findings", "")
        if sbt_findings:
            fio2_match = re.search(r'FiO2\s*(\d+\.?\d*)', sbt_findings, re.IGNORECASE)
            if fio2_match:
                fio2_val = float(fio2_match.group(1))
                FiO2 = fio2_val / 100.0 if fio2_val > 1 else fio2_val

    # Then check admission/accessory examination data
    if FiO2 is None:
        for text_field in [admit_data.get("accessory_examination", ""),
                           admit_data.get("present_illness", "")]:
            if FiO2 is not None:
                break
            abg_fio2_match = re.search(r'(?:blood gas|ABG|PaO2)[^.;]*FiO2\s*(\d+\.?\d*)', text_field, re.IGNORECASE)
            if abg_fio2_match:
                fio2_val = float(abg_fio2_match.group(1))
                FiO2 = fio2_val / 100.0 if fio2_val > 1 else fio2_val
            else:
                fio2_match = re.search(r'FiO2\s*(\d+\.?\d*)', text_field, re.IGNORECASE)
                if fio2_match:
                    fio2_val = float(fio2_match.group(1))
                    FiO2 = fio2_val / 100.0 if fio2_val > 1 else fio2_val

    # Hemoglobin - check all available text fields
    Hb = None
    sbt_findings_val = exam_data.get("sbt_findings", "")
    for text_field in [admit_data.get("accessory_examination", ""),
                       admit_data.get("physical_examination", ""),
                       admit_data.get("present_illness", ""),
                       pa_findings,
                       sbt_findings_val,
                       vent_findings]:
        if Hb is not None:
            break
        for pattern in [r'(?:hemoglobin|Hb|Hgb)\s*:?\s*(\d+\.?\d*)\s*g/dL',
                        r'(?:hemoglobin|Hb|Hgb)\s*(\d+\.?\d*)\s*g/dL',
                        r'Hb\s*(\d+\.?\d*)']:
            hb_match = re.search(pattern, text_field, re.IGNORECASE)
            if hb_match:
                Hb = float(hb_match.group(1))
                break

    # Default Hb if not found in database
    if Hb is None:
        Hb = 11.0

    # Barometric pressure (sea level default)
    Patm = 760.0

    return {
        "pH": pH,
        "PaCO2": PaCO2,
        "PaO2": PaO2,
        "HCO3": HCO3,
        "SaO2": SaO2,
        "SvO2": SvO2,
        "SpvO2": SpvO2,
        "CO": CO,
        "Hb": Hb,
        "FiO2": FiO2,
        "Patm": Patm
    }


def estimate_pvo2_from_svo2(SvO2: float, P50: float = 26.6, n: float = 2.7) -> float:
    """
    Estimate mixed venous PO2 from SvO2 using the inverse Hill equation.

    The Hill equation: SvO2 = (PvO2^n) / (PvO2^n + P50^n)
    Inverse: PvO2 = P50 * (SvO2 / (1 - SvO2))^(1/n)

    Args:
        SvO2: Mixed venous oxygen saturation in percent (0-100)
        P50: P50 value (default 26.6 mmHg)
        n: Hill coefficient (default 2.7)

    Returns:
        Estimated PvO2 in mmHg
    """
    svo2_fraction = SvO2 / 100.0
    if svo2_fraction >= 1.0:
        return 200.0
    if svo2_fraction <= 0.0:
        return 0.0
    ratio = svo2_fraction / (1.0 - svo2_fraction)
    PvO2 = P50 * (ratio ** (1.0 / n))
    return PvO2


def calculate_shunt_fraction(params: dict) -> dict:
    """
    Calculate the intrapulmonary shunt fraction (Qs/Qt).

    Steps:
    1. Calculate PAO2 using the alveolar gas equation
    2. Determine end-capillary O2 saturation (use measured pulmonary venous sat if available)
    3. Calculate O2 contents for all three compartments
    4. Apply the shunt equation
    """

    PaO2 = params["PaO2"]
    PaCO2 = params["PaCO2"]
    SaO2 = params["SaO2"]
    SvO2 = params["SvO2"]
    SpvO2 = params["SpvO2"]
    Hb = params["Hb"]
    FiO2 = params["FiO2"]
    Patm = params["Patm"]
    CO = params["CO"]

    # Constants
    PH2O = 47.0
    RQ = 0.8
    O2_CAPACITY = 1.34
    O2_SOLUBILITY = 0.0031

    # Step 1: Calculate PAO2 (alveolar gas equation)
    PAO2 = FiO2 * (Patm - PH2O) - (PaCO2 / RQ)

    # Step 2: Determine end-capillary saturation (ScO2)
    if SpvO2 is not None:
        ScO2 = SpvO2
    else:
        if PAO2 >= 150:
            ScO2 = 100.0
        else:
            P50 = 26.6
            n = 2.7
            ScO2 = (PAO2 ** n) / (PAO2 ** n + P50 ** n) * 100.0

    # Step 3: Estimate PvO2 from SvO2
    PvO2 = estimate_pvo2_from_svo2(SvO2)

    # Step 4: Calculate O2 contents (mL/dL)
    CcO2 = (Hb * O2_CAPACITY * ScO2 / 100.0) + (O2_SOLUBILITY * PAO2)
    CaO2 = (Hb * O2_CAPACITY * SaO2 / 100.0) + (O2_SOLUBILITY * PaO2)
    CvO2 = (Hb * O2_CAPACITY * SvO2 / 100.0) + (O2_SOLUBILITY * PvO2)

    # Step 5: Calculate shunt fraction
    denominator = CcO2 - CvO2
    if denominator == 0:
        shunt_fraction = 0.0
    else:
        shunt_fraction = ((CcO2 - CaO2) / denominator) * 100.0

    # Interpretation
    if shunt_fraction < 5:
        interpretation = "Normal (physiological shunt)"
    elif shunt_fraction < 10:
        interpretation = "Mild shunt; acceptable for SBT consideration"
    elif shunt_fraction < 20:
        interpretation = "Moderate shunt; may require PEEP optimization before weaning"
    else:
        interpretation = "Severe shunt; weaning likely unsafe; focus on treating underlying cause"

    return {
        "PAO2": round(PAO2, 1),
        "ScO2": round(ScO2, 1),
        "PvO2_estimated": round(PvO2, 1),
        "CcO2": round(CcO2, 2),
        "CaO2": round(CaO2, 2),
        "CvO2": round(CvO2, 2),
        "shunt_fraction": round(shunt_fraction, 1),
        "interpretation": interpretation,
        "inputs_used": {
            "FiO2": FiO2,
            "PaO2": PaO2,
            "PaCO2": PaCO2,
            "SaO2": SaO2,
            "SvO2": SvO2,
            "SpvO2": SpvO2,
            "Hb": Hb,
            "CO": CO,
            "Patm": Patm
        }
    }


async def main_async(patient_id: str):
    """Main async function to calculate shunt fraction for a patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get data from all sources
        lab_data = await get_lab_data(patient_id, manager)
        exam_data = await get_exam_data(patient_id, manager)
        admit_data = await get_admit_data(patient_id, manager)

        # Step 2: Parse and extract specific values
        params = parse_all_data(lab_data, exam_data, admit_data)

        # Validate required parameters
        required = ["PaO2", "PaCO2", "SaO2", "SvO2", "Hb", "FiO2"]
        missing = [k for k in required if params.get(k) is None]
        if missing:
            print(f"ERROR: Missing required parameters: {', '.join(missing)}")
            print(f"Available parameters: {params}")
            sys.exit(1)

        # Step 3: Calculate shunt fraction
        results = calculate_shunt_fraction(params)

        # Step 4: Output results
        print("=" * 60)
        print("SHUNT FRACTION (INVASIVE) - Qs/Qt CALCULATION")
        print("=" * 60)
        print()
        print("INPUT PARAMETERS:")
        inp = results["inputs_used"]
        print(f"  FiO2:                  {inp['FiO2']:.2f}")
        print(f"  PaO2:                  {inp['PaO2']:.1f} mmHg")
        print(f"  PaCO2:                 {inp['PaCO2']:.1f} mmHg")
        print(f"  SaO2 (arterial):       {inp['SaO2']:.1f}%")
        print(f"  SvO2 (mixed venous):   {inp['SvO2']:.1f}%")
        if inp['SpvO2'] is not None:
            print(f"  SpvO2 (pulm. venous):  {inp['SpvO2']:.1f}%")
        else:
            print("  SpvO2 (pulm. venous):  Not measured")
        print(f"  Hemoglobin:            {inp['Hb']:.1f} g/dL")
        if inp['CO'] is not None:
            print(f"  Cardiac Output:        {inp['CO']:.1f} L/min")
        else:
            print("  Cardiac Output:        N/A")
        print(f"  Barometric Pressure:   {inp['Patm']:.0f} mmHg")
        print()
        print("CALCULATION STEPS:")
        print("  Step 1: Alveolar Gas Equation")
        print(f"    PAO2 = FiO2 x (Patm - PH2O) - PaCO2/RQ")
        print(f"    PAO2 = {inp['FiO2']:.2f} x ({inp['Patm']:.0f} - 47) - {inp['PaCO2']:.1f}/0.8")
        print(f"    PAO2 = {results['PAO2']:.1f} mmHg")
        print()
        print("  Step 2: End-Capillary O2 Saturation")
        if inp['SpvO2'] is not None:
            print(f"    ScO2 = SpvO2 (measured pulmonary venous) = {results['ScO2']:.1f}%")
        else:
            print(f"    ScO2 estimated from PAO2 = {results['ScO2']:.1f}%")
        print()
        print("  Step 3: Estimated PvO2 from SvO2")
        print(f"    PvO2 = {results['PvO2_estimated']:.1f} mmHg (from Hill equation, P50=26.6, n=2.7)")
        print()
        print("  Step 4: O2 Content Calculations (mL/dL)")
        print(f"    CcO2 = (Hb x 1.34 x ScO2/100) + (0.0031 x PAO2)")
        print(f"         = ({inp['Hb']:.1f} x 1.34 x {results['ScO2']:.1f}/100) + (0.0031 x {results['PAO2']:.1f})")
        print(f"         = {results['CcO2']:.2f} mL/dL")
        print()
        print(f"    CaO2 = (Hb x 1.34 x SaO2/100) + (0.0031 x PaO2)")
        print(f"         = ({inp['Hb']:.1f} x 1.34 x {inp['SaO2']:.1f}/100) + (0.0031 x {inp['PaO2']:.1f})")
        print(f"         = {results['CaO2']:.2f} mL/dL")
        print()
        print(f"    CvO2 = (Hb x 1.34 x SvO2/100) + (0.0031 x PvO2)")
        print(f"         = ({inp['Hb']:.1f} x 1.34 x {inp['SvO2']:.1f}/100) + (0.0031 x {results['PvO2_estimated']:.1f})")
        print(f"         = {results['CvO2']:.2f} mL/dL")
        print()
        print("  Step 5: Shunt Fraction")
        print(f"    Qs/Qt = (CcO2 - CaO2) / (CcO2 - CvO2) x 100%")
        print(f"         = ({results['CcO2']:.2f} - {results['CaO2']:.2f}) / ({results['CcO2']:.2f} - {results['CvO2']:.2f}) x 100%")
        print(f"         = {results['CcO2'] - results['CaO2']:.2f} / {results['CcO2'] - results['CvO2']:.2f} x 100%")
        print(f"         = {results['shunt_fraction']:.1f}%")
        print()
        print("=" * 60)
        print("RESULTS:")
        print(f"  Shunt Fraction (Qs/Qt): {results['shunt_fraction']:.1f}%")
        print(f"  Interpretation:         {results['interpretation']}")
        print("=" * 60)
        print()
        print("INTERPRETATION GUIDE:")
        print("  < 5%  : Normal (physiological shunt)")
        print("  5-10% : Mild shunt; acceptable for SBT consideration")
        print("  10-20%: Moderate shunt; may require PEEP optimization")
        print("  > 20% : Severe shunt; weaning likely unsafe")

        # JSON output for programmatic use
        print()
        print("JSON_OUTPUT:")
        print(json.dumps(results, indent=2))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate invasive shunt fraction (Qs/Qt) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
