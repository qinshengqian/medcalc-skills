import os
import sys
import json
import re
import argparse
import asyncio
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP SQL result into a list of row dicts.
    
    The MCP returns a JSON string like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}]}]
    """
    if result is None:
        return []
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []
    # Result is a list of {sql_id, result: [rows]}
    if isinstance(result, list):
        all_rows = []
        for item in result:
            if isinstance(item, dict):
                inner = item.get("result", [])
                if isinstance(inner, list):
                    all_rows.extend(inner)
            elif isinstance(item, list):
                all_rows.extend(item)
        return all_rows
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant data for PRESET score from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs for MAP (systolic and diastolic pressures) and hospital days
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure, days_in_hospital
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Query admission record for documented MAP value
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, accessory_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
            ORDER BY create_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Query laboratory results for lactate, pH, and platelets
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, test_report_name
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid IS NOT FALSE
              AND test_item_name IN ('Lactate', 'pH', 'pH (arterial)', 'pH, arterial', 'Platelets', 'Platelet count', 'Platelet Count')
            ORDER BY report_time DESC NULLS LAST
            """
        }
    )

    await manager.cleanup()

    vitals_rows = parse_mcp_result(vitals_result)
    labs_rows = parse_mcp_result(labs_result)

    systolic = None
    diastolic = None
    hospital_days = None

    if vitals_rows and len(vitals_rows) > 0:
        row = vitals_rows[0]
        sp = row.get("systolic_pressure")
        dp = row.get("diastolic_pressure")
        hd = row.get("days_in_hospital")
        if sp is not None:
            try:
                systolic = float(re.sub(r'[^0-9.]', '', str(sp)))
            except (ValueError, TypeError):
                pass
        if dp is not None:
            try:
                diastolic = float(re.sub(r'[^0-9.]', '', str(dp)))
            except (ValueError, TypeError):
                pass
        if hd is not None:
            try:
                hospital_days = int(hd)
            except (ValueError, TypeError):
                pass

    # Parse admission record for documented MAP
    admit_rows = parse_mcp_result(admit_result)
    admit_map = None
    if admit_rows and len(admit_rows) > 0:
        for row in admit_rows:
            for field in [row.get("physical_examination", ""), row.get("accessory_examination", "")]:
                if field:
                    map_match = re.search(r'MAP\s*(\d+(?:\.\d+)?)\s*mm\s*Hg', field, re.IGNORECASE)
                    if map_match:
                        admit_map = float(map_match.group(1))
                        break
            if admit_map is not None:
                break

    # Calculate MAP
    map_value = None
    map_estimated = False
    map_source = ""
    if systolic is not None and diastolic is not None:
        map_value = (systolic + 2 * diastolic) / 3.0
        map_source = "calculated from SBP/DBP"
    elif admit_map is not None:
        map_value = admit_map
        map_source = "from admission record"
    elif systolic is not None and diastolic is None:
        # Estimate MAP from systolic alone using clinical approximation
        # DBP ≈ 0.6 × SBP → MAP = (SBP + 1.2 × SBP) / 3 = 0.733 × SBP
        map_value = systolic * 0.733
        map_estimated = True
        map_source = "estimated from SBP alone"

    # Parse laboratory results
    lactate = None
    ph = None
    platelets = None

    for row in labs_rows:
        item_name = row.get("test_item_name", "")
        test_result = row.get("test_result")
        if test_result is None:
            continue

        try:
            val = float(test_result)
        except (ValueError, TypeError):
            continue

        # Take the first (most recent) value for each test item,
        # since results are ordered by report_time DESC
        if "Lactate" in item_name and lactate is None:
            lactate = val
        elif "pH" in item_name and ph is None:
            ph = val
        elif "Platelet" in item_name and platelets is None:
            platelets = val

    return {
        "map_mmhg": map_value,
        "map_estimated": map_estimated,
        "map_source": map_source,
        "lactate_mmol_per_L": lactate,
        "ph": ph,
        "platelets_per_uL": platelets,
        "hospital_days_pre_ecmo": hospital_days
    }


def calculate_preset_score(map_mmhg, lactate, ph, platelets, hospital_days):
    """Calculate the PRESET score based on the five parameters."""
    score = 0
    details = []

    # Mean Arterial Pressure (mmHg)
    if map_mmhg is not None:
        if map_mmhg > 100:
            pts = 0
        elif 91 <= map_mmhg <= 100:
            pts = 1
        elif 81 <= map_mmhg <= 90:
            pts = 2
        elif 71 <= map_mmhg <= 80:
            pts = 3
        else:  # <= 70
            pts = 4
        score += pts
        details.append(f"MAP {map_mmhg:.0f} mmHg -> +{pts}")
    else:
        details.append("MAP: Not available")

    # Lactate concentration (mmol/L)
    if lactate is not None:
        if lactate <= 1.50:
            pts = 0
        elif 1.51 <= lactate <= 3.00:
            pts = 1
        elif 3.01 <= lactate <= 6.00:
            pts = 2
        elif 6.01 <= lactate <= 10.00:
            pts = 3
        else:  # > 10.00
            pts = 4
        score += pts
        details.append(f"Lactate {lactate:.1f} mmol/L -> +{pts}")
    else:
        details.append("Lactate: Not available")

    # Arterial pH
    if ph is not None:
        if ph > 7.300:
            pts = 0
        elif 7.201 <= ph <= 7.300:
            pts = 1
        elif 7.101 <= ph <= 7.200:
            pts = 2
        else:  # <= 7.100
            pts = 3
        score += pts
        details.append(f"pH {ph:.2f} -> +{pts}")
    else:
        details.append("pH: Not available")

    # Platelet count (x1000 cells/uL)
    if platelets is not None:
        if platelets > 200:
            pts = 0
        elif 101 <= platelets <= 200:
            pts = 1
        else:  # <= 100
            pts = 2
        score += pts
        details.append(f"Platelets {platelets:.0f} x10^3/uL -> +{pts}")
    else:
        details.append("Platelets: Not available")

    # Hospital days pre-ECMO
    if hospital_days is not None:
        if hospital_days <= 2:
            pts = 0
        elif 3 <= hospital_days <= 7:
            pts = 1
        else:  # > 7
            pts = 2
        score += pts
        details.append(f"Hospital days pre-ECMO {hospital_days} -> +{pts}")
    else:
        details.append("Hospital days pre-ECMO: Not available")

    # Determine risk class and mortality
    if score <= 5:
        risk_class = "Class I"
        mortality = "~26%"
    elif 6 <= score <= 8:
        risk_class = "Class II"
        mortality = "~47%"
    elif 9 <= score <= 11:
        risk_class = "Class III"
        mortality = "~65%"
    else:
        risk_class = "Class IV"
        mortality = "~82%"

    return {
        "preset_score": score,
        "risk_class": risk_class,
        "icu_mortality": mortality,
        "details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="Calculate PRESET Score for ECMO survival prediction")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    # Fetch patient data from EHR
    data = await fetch_patient_data(args.patient_id)

    print(f"=== PRESET Score Calculation for {args.patient_id} ===")
    print(f"MAP: {data['map_mmhg']:.1f} mmHg" + (f" ({data['map_source']})" if data.get('map_source') else "") + (" (estimated)" if data.get('map_estimated') else "") if data['map_mmhg'] else "MAP: Not available")
    print(f"Lactate: {data['lactate_mmol_per_L']:.1f} mmol/L" if data['lactate_mmol_per_L'] else "Lactate: Not available")
    print(f"pH: {data['ph']:.2f}" if data['ph'] else "pH: Not available")
    print(f"Platelets: {data['platelets_per_uL']:.0f} x10^3/uL" if data['platelets_per_uL'] else "Platelets: Not available")
    print(f"Hospital Days Pre-ECMO: {data['hospital_days_pre_ecmo']}")
    print()

    # Calculate score
    result = calculate_preset_score(
        map_mmhg=data["map_mmhg"],
        lactate=data["lactate_mmol_per_L"],
        ph=data["ph"],
        platelets=data["platelets_per_uL"],
        hospital_days=data["hospital_days_pre_ecmo"]
    )

    print("Scoring Breakdown:")
    for detail in result["details"]:
        print(f"  - {detail}")
    print()
    print(f"PRESET Score: {result['preset_score']}")
    print(f"Risk Class: {result['risk_class']}")
    print(f"Estimated ICU Mortality: {result['icu_mortality']}")


if __name__ == "__main__":
    asyncio.run(main())