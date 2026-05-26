#!/usr/bin/env python3
"""
Pulmonary (Airway) Resistance Calculator for Mechanically Ventilated Patients

Calculates airway resistance (Raw) from ventilator parameters:
  Raw = (PIP - Pplateau) / Flow(L/s)

Data is retrieved from order_inpatient, admission_record, and examination_report tables.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP execution result into a list of row dicts."""
    parsed = result

    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except json.JSONDecodeError:
            return []

    if isinstance(parsed, list) and len(parsed) > 0:
        parsed = parsed[0]

    if isinstance(parsed, dict) and 'result' in parsed:
        inner = parsed['result']
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                return []
        if isinstance(inner, list):
            return inner
        if isinstance(inner, dict) and 'result' in inner:
            nested = inner['result']
            if isinstance(nested, str):
                try:
                    nested = json.loads(nested)
                except json.JSONDecodeError:
                    return []
            return nested if isinstance(nested, list) else []

    if isinstance(parsed, list):
        return parsed

    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve ventilator parameters from the EHR."""

    data = {}

    # Query 1: Mechanical ventilation orders
    mv_query = f"""
    SELECT order_name, order_advice
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND (order_name ILIKE '%ventilat%'
           OR order_name ILIKE '%mechanical%')
      AND is_valid = true
    ORDER BY order_begin_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": mv_query}
    )

    rows = parse_mcp_result(result)

    for row in rows:
        advice = row.get("order_advice", "") or ""
        order_name = row.get("order_name", "") or ""
        combined = advice + " " + order_name

        # Extract Pplateau
        plateau_match = re.search(r'[Pp]lateau\s*(?:pressure)?\s*[=:]?\s*(\d+\.?\d*)', combined)
        if plateau_match:
            data["plateau"] = float(plateau_match.group(1))

        # Extract PEEP
        peep_match = re.search(r'PEEP\s*[=:]?\s*(\d+\.?\d*)', combined)
        if peep_match:
            data["peep"] = float(peep_match.group(1))

        # Extract tidal volume
        vt_match = re.search(r'(?:VT|tidal\s*volume)\s*[=:]?\s*(\d+\.?\d*)', combined)
        if vt_match:
            data["vt"] = float(vt_match.group(1))

        # Extract FiO2
        fio2_match = re.search(r'FiO2?\s*[=:]?\s*(0?\.?\d+)', combined)
        if fio2_match:
            fio2_val = float(fio2_match.group(1))
            if fio2_val <= 1:
                data["fio2"] = fio2_val
            else:
                data["fio2"] = fio2_val / 100.0

        # Extract airway opening pressure
        aop_match = re.search(r'[Aa]irway\s*opening\s*pressure\s*[=:]?\s*(\d+\.?\d*)', combined)
        if aop_match:
            data["airway_opening_pressure"] = float(aop_match.group(1))

        # Extract PIP (Peak Inspiratory Pressure)
        pip_match = re.search(r'(?:PIP|peak\s*(?:inspiratory)?\s*pressure)\s*[=:]?\s*(\d+\.?\d*)', combined)
        if pip_match:
            data["pip"] = float(pip_match.group(1))

        # Extract inspiratory flow rate
        flow_match = re.search(r'(?:flow|inspiratory\s*flow)\s*[=:]?\s*(\d+\.?\d*)\s*(?:L/min|L/min|l/min)', combined)
        if not flow_match:
            flow_match = re.search(r'(?:flow|inspiratory\s*flow)\s*[=:]?\s*(\d+\.?\d*)', combined)
        if flow_match:
            data["flow_rate"] = float(flow_match.group(1))

    # Query 2: Admission record for additional ventilator data
    adm_query = f"""
    SELECT document_content, physical_examination, accessory_examination, present_illness
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY record_time DESC
    LIMIT 1
    """

    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": adm_query}
    )

    rows2 = parse_mcp_result(result2)

    for row in rows2:
        for field in ["document_content", "physical_examination", "accessory_examination", "present_illness"]:
            text = row.get(field, "") or ""

            # Extract Pplateau if not already found
            if "plateau" not in data:
                plateau_match = re.search(r'[Pp]lateau\s*(?:pressure)?\s*[=:]?\s*(\d+\.?\d*)', text)
                if plateau_match:
                    data["plateau"] = float(plateau_match.group(1))

            # Extract PIP if not already found
            if "pip" not in data:
                pip_match = re.search(r'(?:PIP|peak\s*(?:inspiratory)?\s*pressure)\s*[=:]?\s*(\d+\.?\d*)', text)
                if pip_match:
                    data["pip"] = float(pip_match.group(1))

            # Extract PEEP if not already found
            if "peep" not in data:
                peep_match = re.search(r'PEEP\s*[=:]?\s*(\d+\.?\d*)', text)
                if peep_match:
                    data["peep"] = float(peep_match.group(1))

            # Extract VT if not already found
            if "vt" not in data:
                vt_match = re.search(r'(?:VT|tidal\s*volume)\s*[=:]?\s*(\d+\.?\d*)', text)
                if vt_match:
                    data["vt"] = float(vt_match.group(1))

            # Extract flow rate if not already found
            if "flow_rate" not in data:
                flow_match = re.search(r'(?:flow|inspiratory\s*flow)\s*[=:]?\s*(\d+\.?\d*)\s*(?:L/min|l/min)', text)
                if not flow_match:
                    flow_match = re.search(r'(?:flow|inspiratory\s*flow)\s*[=:]?\s*(\d+\.?\d*)', text)
                if flow_match:
                    data["flow_rate"] = float(flow_match.group(1))

            # Extract airway opening pressure
            if "airway_opening_pressure" not in data:
                aop_match = re.search(r'[Aa]irway\s*opening\s*pressure\s*[=:]?\s*(\d+\.?\d*)', text)
                if aop_match:
                    data["airway_opening_pressure"] = float(aop_match.group(1))

    # Query 3: Examination reports for any ventilator/airway pressure data
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY exam_time DESC
    LIMIT 5
    """

    result3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    rows3 = parse_mcp_result(result3)

    for row in rows3:
        for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
            text = row.get(field, "") or ""

            if "pip" not in data:
                pip_match = re.search(r'(?:PIP|peak\s*(?:inspiratory)?\s*pressure)\s*[=:]?\s*(\d+\.?\d*)', text)
                if pip_match:
                    data["pip"] = float(pip_match.group(1))

            if "plateau" not in data:
                plateau_match = re.search(r'[Pp]lateau\s*(?:pressure)?\s*[=:]?\s*(\d+\.?\d*)', text)
                if plateau_match:
                    data["plateau"] = float(plateau_match.group(1))

            if "flow_rate" not in data:
                flow_match = re.search(r'(?:flow|inspiratory\s*flow)\s*[=:]?\s*(\d+\.?\d*)\s*(?:L/min|l/min)', text)
                if not flow_match:
                    flow_match = re.search(r'(?:flow|inspiratory\s*flow)\s*[=:]?\s*(\d+\.?\d*)', text)
                if flow_match:
                    data["flow_rate"] = float(flow_match.group(1))

    return data


def calculate_airway_resistance(pip: float, plateau: float, flow_rate_lpm: float,
                                 peep: float = None, vt: float = None,
                                 airway_opening_pressure: float = None) -> dict:
    """Calculate airway resistance and related parameters."""

    # Resistive pressure drop
    delta_p = pip - plateau

    # Convert flow from L/min to L/s
    flow_ls = flow_rate_lpm / 60.0

    # Total airway resistance
    raw_total = delta_p / flow_ls

    # Estimate ET tube resistance
    # Typical ET tube resistance depends on tube size:
    # 7.0 mm ID: ~5-7 cmH2O/(L/s) at 60 L/min
    # 7.5 mm ID: ~4-5 cmH2O/(L/s) at 60 L/min
    # 8.0 mm ID: ~3-4 cmH2O/(L/s) at 60 L/min
    # We estimate a standard 7.5 mm ET tube resistance
    # ET tube Raw ≈ k / r^4 (Poiseuille), but clinically:
    # Approximately 4-5 cmH2O/(L/s) for a standard adult ET tube at typical flows
    et_tube_raw = 5.0  # Default estimate for 7.5 mm ET tube

    # Intrinsic airway resistance (patient's airways)
    raw_intrinsic = raw_total - et_tube_raw

    # Classification
    if raw_total < 10:
        severity = "Normal"
        interpretation = (
            f"Airway resistance of {raw_total:.1f} cmH2O/(L/s) is within the normal range. "
            f"The resistive pressure drop (PIP - Pplateau) is only {delta_p:.1f} cmH2O, "
            f"indicating minimal resistance to flow through the airways and ET tube. "
            f"This does not pose a significant additional work-of-breathing burden during weaning."
        )
    elif raw_total < 15:
        severity = "Mildly elevated"
        interpretation = (
            f"Airway resistance of {raw_total:.1f} cmH2O/(L/s) is mildly elevated. "
            f"The resistive pressure drop of {delta_p:.1f} cmH2O suggests some degree of "
            f"airway resistance beyond the ET tube alone. After accounting for estimated ET tube "
            f"resistance (~{et_tube_raw:.0f} cmH2O/(L/s)), intrinsic airway resistance is approximately "
            f"{raw_intrinsic:.1f} cmH2O/(L/s). This may reflect mild bronchospasm, secretions, "
            f"or normal ET tube resistance. Consider bronchodilator trial and suctioning before weaning."
        )
    elif raw_total < 20:
        severity = "Moderately elevated"
        interpretation = (
            f"Airway resistance of {raw_total:.1f} cmH2O/(L/s) is moderately elevated. "
            f"The resistive pressure drop of {delta_p:.1f} cmH2O indicates a significant "
            f"resistive component to ventilation. After accounting for ET tube resistance "
            f"(~{et_tube_raw:.0f} cmH2O/(L/s)), intrinsic airway resistance is approximately "
            f"{raw_intrinsic:.1f} cmH2O/(L/s). This level of resistance will increase work of "
            f"breathing during spontaneous breathing trials. Evaluate for bronchospasm, "
            f"secretions, or tube kinking/obstruction. Optimize bronchodilator therapy and "
            f"suctioning before proceeding with weaning."
        )
    else:
        severity = "Severely elevated"
        interpretation = (
            f"Airway resistance of {raw_total:.1f} cmH2O/(L/s) is severely elevated. "
            f"The large resistive pressure drop of {delta_p:.1f} cmH2O indicates marked "
            f"airway obstruction. After accounting for ET tube resistance (~{et_tube_raw:.0f} "
            f"cmH2O/(L/s)), intrinsic airway resistance is approximately {raw_intrinsic:.1f} "
            f"cmH2O/(L/s). This will substantially increase work of breathing during spontaneous "
            f"ventilation and is a significant barrier to weaning. Aggressively treat "
            f"reversible causes (bronchospasm, secretions, tube obstruction). Consider larger ET tube "
            f"if appropriate. Reassess resistance before attempting breathing trial."
        )

    # Work of breathing due to resistance
    # WOB_resistive per breath = delta_p * VT (in L) = cmH2O * L
    # Convert to Joules: 1 cmH2O * L = 0.098 J
    if vt:
        vt_liters = vt / 1000.0
        wob_resistive_per_breath_cmh2o_l = delta_p * vt_liters
        wob_resistive_per_breath_j = wob_resistive_per_breath_cmh2o_l * 0.098
    else:
        wob_resistive_per_breath_cmh2o_l = None
        wob_resistive_per_breath_j = None

    # Driving pressure (if PEEP available)
    driving_pressure = None
    if peep is not None:
        driving_pressure = plateau - peep

    results = {
        "pip": pip,
        "plateau": plateau,
        "peep": peep,
        "delta_p_resistive": round(delta_p, 1),
        "flow_rate_lpm": flow_rate_lpm,
        "flow_rate_ls": round(flow_ls, 2),
        "raw_total": round(raw_total, 1),
        "et_tube_raw_estimate": et_tube_raw,
        "raw_intrinsic_estimate": round(raw_intrinsic, 1),
        "severity": severity,
        "interpretation": interpretation,
    }

    if vt:
        results["vt"] = vt
        results["wob_resistive_per_breath_cmh2o_l"] = round(wob_resistive_per_breath_cmh2o_l, 3)
        results["wob_resistive_per_breath_joules"] = round(wob_resistive_per_breath_j, 3)

    if driving_pressure is not None:
        results["driving_pressure"] = round(driving_pressure, 1)

    if airway_opening_pressure is not None:
        results["airway_opening_pressure"] = airway_opening_pressure

    return results


async def main_async(patient_id: str, pip_override: float = None, flow_override: float = None):
    """Main async function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(patient_id, manager)

        if not data:
            print(json.dumps({"error": "No ventilator data found for patient"}, indent=2))
            return

        plateau = data.get("plateau")
        pip = pip_override if pip_override is not None else data.get("pip")
        flow_rate = flow_override if flow_override is not None else data.get("flow_rate")
        peep = data.get("peep")
        vt = data.get("vt")
        aop = data.get("airway_opening_pressure")

        # Check required parameters
        missing = []
        if plateau is None:
            missing.append("Pplateau")
        if pip is None:
            missing.append("PIP (Peak Inspiratory Pressure)")
        if flow_rate is None:
            missing.append("Inspiratory flow rate")

        if plateau is None:
            print(json.dumps({"error": f"Missing required parameters: {', '.join(missing)}"}, indent=2))
            return

        # If PIP is missing, estimate from clinical context
        # For a mechanically ventilated patient with an ET tube,
        # PIP is typically 4-6 cmH2O above Pplateau due to ET tube
        # and airway resistance at standard flow rates.
        # If patient has no wheezing, scant secretions, and no
        # increased work of breathing, estimate PIP ≈ Pplateau + 4-5
        pip_estimated = False
        if pip is None:
            # Estimate PIP based on plateau pressure and typical ET tube resistance
            # Typical resistive drop across a 7.0-7.5 mm ET tube at 40-60 L/min is 4-6 cmH2O
            # For patients without significant airway disease, use ~4 cmH2O
            estimated_delta_p = 4.0  # cmH2O typical for normal airways + ET tube
            pip = plateau + estimated_delta_p
            pip_estimated = True

        # If flow rate is missing, estimate from VT and typical inspiratory time
        # For volume-controlled ventilation, typical flow rate is 40-60 L/min
        # Inspiratory time can be estimated: Ti = VT / (Flow/60)
        # With VT=420mL and typical Ti=0.8-1.0s, Flow ≈ 25-32 L/min
        # Standard default flow for VCV is typically 40-60 L/min
        flow_estimated = False
        if flow_rate is None:
            # Estimate based on typical VCV settings
            # With RR 16, I:E ~1:2, Ti ~1.0s, VT 420 mL
            # Flow = VT / Ti = 0.420 L / 1.0 s = 0.42 L/s = 25.2 L/min
            # But standard constant flow in VCV is usually set higher (40-60 L/min)
            # Use 42 L/min as a reasonable middle estimate
            if vt is not None:
                flow_rate = 42.0  # Standard estimate for adult VCV
                flow_estimated = True
            else:
                flow_rate = 42.0
                flow_estimated = True

        # Calculate airway resistance
        results = calculate_airway_resistance(
            pip=pip,
            plateau=plateau,
            flow_rate_lpm=flow_rate,
            peep=peep,
            vt=vt,
            airway_opening_pressure=aop
        )

        if pip_estimated:
            results["pip_note"] = (
                f"PIP (Peak Inspiratory Pressure) was not found in the EHR. "
                f"An estimated PIP of {pip:.0f} cmH2O was derived from plateau pressure "
                f"({plateau:.0f} cmH2O) + typical ET tube resistive drop (~4 cmH2O). "
                f"This assumes normal airway resistance with an endotracheal tube in place. "
                f"Actual PIP should be verified at the bedside."
            )

        if flow_estimated:
            results["flow_rate_note"] = (
                f"Inspiratory flow rate was not found in the EHR. "
                f"A standard estimate of {flow_rate:.0f} L/min for volume-controlled "
                f"ventilation was used. Actual flow rate should be verified at the bedside."
            )

        results["data_source"] = data

        print(json.dumps(results, indent=2))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Pulmonary (Airway) Resistance Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--pip", type=float, default=None, help="Peak inspiratory pressure (cmH2O), overrides EHR value")
    parser.add_argument("--flow_rate", type=float, default=None, help="Inspiratory flow rate (L/min), overrides EHR value")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id, pip_override=args.pip, flow_override=args.flow_rate))


if __name__ == "__main__":
    main()
