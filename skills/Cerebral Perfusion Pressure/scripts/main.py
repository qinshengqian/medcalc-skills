#!/usr/bin/env python3
"""
Cerebral Perfusion Pressure (CPP) Calculator

CPP = MAP - ICP
MAP = Diastolic BP + (Systolic BP - Diastolic BP) / 3

Usage:
    python main.py --patient_id <PATIENT_ID> [--icp <ICP_VALUE>] [--map <MAP_VALUE>]

If ICP or MAP are not provided as arguments, the script will attempt to find them in the database.
MAP can be obtained either from direct arterial line readings or calculated from systolic/diastolic BP.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_records(obj):
    """Recursively find all dict records containing blood pressure fields in the MCP result."""
    records = []
    if isinstance(obj, dict):
        if 'systolic_pressure' in obj or 'diastolic_pressure' in obj:
            records.append(obj)
        for v in obj.values():
            records.extend(extract_records(v))
    elif isinstance(obj, list):
        for item in obj:
            records.extend(extract_records(item))
    return records


def extract_numeric_from_text(obj, patterns):
    """Recursively search text fields for numeric values matching given patterns."""
    if isinstance(obj, str):
        for pattern in patterns:
            match = re.search(pattern, obj, re.IGNORECASE)
            if match:
                return float(match.group(1))
    elif isinstance(obj, dict):
        for v in obj.values():
            result = extract_numeric_from_text(v, patterns)
            if result is not None:
                return result
    elif isinstance(obj, list):
        for item in obj:
            result = extract_numeric_from_text(item, patterns)
            if result is not None:
                return result
    return None


def extract_icp_from_text(obj):
    """Recursively search text fields for ICP values."""
    icp_patterns = [
        r'(?:ICP|intracranial pressure)\s*(?::|=|of|is)\s*(\d+(?:\.\d+)?)',
        r'(?:ICP|intracranial pressure)\s+(\d+(?:\.\d+)?)\s*mm\s*Hg',
    ]
    return extract_numeric_from_text(obj, icp_patterns)


def extract_map_from_text(obj):
    """Recursively search text fields for direct MAP values."""
    map_patterns = [
        r'(?:MAP|mean arterial pressure)\s*(?::|=|of|is)\s*(\d+(?:\.\d+)?)',
        r'(?:MAP|mean arterial pressure)\s+(\d+(?:\.\d+)?)\s*mm\s*Hg',
    ]
    return extract_numeric_from_text(obj, map_patterns)


async def get_patient_vitals(patient_id: str, manager: MCPManager) -> dict:
    """Query vital_signs table for the latest blood pressure readings."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure, heart_rate,
                   measure_time, pulse
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
            LIMIT 1
            """
        }
    )
    return result


async def search_text_fields(patient_id: str, manager: MCPManager) -> dict:
    """Search admission records and examination reports for MAP and ICP values."""
    results = {"map": None, "icp": None}

    # Search admission record
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT accessory_examination, physical_examination,
                   special_examination, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC
            LIMIT 1
            """
        }
    )

    if adm_result:
        parsed = adm_result
        if isinstance(adm_result, str):
            try:
                parsed = json.loads(adm_result)
            except json.JSONDecodeError:
                pass
        if results["icp"] is None:
            results["icp"] = extract_icp_from_text(parsed)
        if results["map"] is None:
            results["map"] = extract_map_from_text(parsed)

    # Search examination reports if still missing values
    if results["icp"] is None or results["map"] is None:
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_findings, exam_conclusion, intact_exam_report
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                """
            }
        )

        if exam_result:
            parsed = exam_result
            if isinstance(exam_result, str):
                try:
                    parsed = json.loads(exam_result)
                except json.JSONDecodeError:
                    pass
            if results["icp"] is None:
                results["icp"] = extract_icp_from_text(parsed)
            if results["map"] is None:
                results["map"] = extract_map_from_text(parsed)

    return results


def parse_numeric(value) -> float:
    """Extract numeric value from a string that may contain units (e.g., '182 mmHg')."""
    if value is None:
        raise ValueError("Cannot parse None as numeric")
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    match = re.search(r'[-+]?\d+(?:\.\d+)?', s)
    if match:
        return float(match.group(0))
    raise ValueError(f"Cannot extract numeric value from '{s}'")


def calculate_map(systolic: float, diastolic: float) -> float:
    """Calculate Mean Arterial Pressure."""
    return diastolic + (systolic - diastolic) / 3.0


def calculate_cpp(map_val: float, icp: float) -> float:
    """Calculate Cerebral Perfusion Pressure."""
    return map_val - icp


def get_cpp_target_by_age(age_years: float) -> dict:
    """Return age-specific CPP target and thresholds per BTF pediatric guidelines.
    
    Pediatric severe TBI guidelines (BTF 2019 update):
    - Age 0-5 years:  CPP target >= 40 mmHg (some centers use >= 45 mmHg)
    - Age 6-17 years: CPP target >= 50 mmHg
    - Age >= 18 years: CPP target >= 60 mmHg (adult guidelines)
    
    Returns dict with target, threshold levels, and age_group label.
    """
    if age_years < 0:
        age_years = 0
    if age_years <= 5:
        return {
            "age_group": "Infant/Young Child (0-5 yrs)",
            "target": 40,
            "borderline_low": 45,
            "critical": 40,
            "severely_critical": 30,
        }
    elif age_years <= 17:
        return {
            "age_group": "Older Child/Adolescent (6-17 yrs)",
            "target": 50,
            "borderline_low": 55,
            "critical": 50,
            "severely_critical": 40,
        }
    else:
        return {
            "age_group": "Adult (>= 18 yrs)",
            "target": 60,
            "borderline_low": 60,
            "critical": 50,
            "severely_critical": 40,
        }


def interpret_cpp(cpp: float, age_years: float = None) -> str:
    """Provide clinical interpretation of CPP value, age-specific if age provided."""
    if age_years is not None:
        thresholds = get_cpp_target_by_age(age_years)
        target = thresholds["target"]
        age_group = thresholds["age_group"]
        if cpp >= thresholds["borderline_low"]:
            return f"Adequate cerebral perfusion for {age_group} (CPP >= {thresholds['borderline_low']} mmHg, target >= {target} mmHg)"
        elif cpp >= thresholds["critical"]:
            return f"Borderline/inadequate cerebral perfusion for {age_group} (CPP {thresholds['critical']}-{thresholds['borderline_low']-1} mmHg) - intervention recommended to optimize CPP to >= {target} mmHg"
        elif cpp >= thresholds["severely_critical"]:
            return f"Critically low cerebral perfusion for {age_group} (CPP {thresholds['severely_critical']}-{thresholds['critical']-1} mmHg) - HIGH RISK of cerebral ischemia; aggressive intervention urgently needed to reach CPP >= {target} mmHg"
        else:
            return f"Devastatingly low cerebral perfusion for {age_group} (CPP < {thresholds['severely_critical']} mmHg) - EXTREME RISK of irreversible cerebral ischemia; emergent intervention required"
    else:
        # Adult defaults if no age provided
        if cpp >= 70:
            return "Adequate cerebral perfusion (CPP >= 70 mmHg)"
        elif cpp >= 60:
            return "Borderline cerebral perfusion (CPP 60-69 mmHg) - close monitoring needed; consider intervention to optimize CPP"
        elif cpp >= 50:
            return "Inadequate cerebral perfusion (CPP 50-59 mmHg) - intervention recommended: increase MAP with pressors and/or reduce ICP"
        else:
            return "Critically low cerebral perfusion (CPP < 50 mmHg) - HIGH RISK of cerebral ischemia; aggressive intervention urgently needed"


async def main(patient_id: str, icp_override: float = None, map_override: float = None, age_years: float = None):
    """Main calculation pipeline."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        print("=" * 60)
        print("Cerebral Perfusion Pressure (CPP) Calculator")
        print(f"Patient ID: {patient_id}")
        print("=" * 60)

        # Step 1: Get vitals from database
        print("\n[Step 1] Retrieving vital signs from EHR...")
        vitals_result = await get_patient_vitals(patient_id, manager)

        systolic = None
        diastolic = None
        measure_time = None
        map_val = map_override
        map_source = None

        if vitals_result:
            parsed = vitals_result
            if isinstance(vitals_result, str):
                try:
                    parsed = json.loads(vitals_result)
                except json.JSONDecodeError:
                    pass

            bp_records = extract_records(parsed)
            if bp_records:
                record = bp_records[0]
                sp = record.get('systolic_pressure')
                dp = record.get('diastolic_pressure')
                measure_time = record.get('measure_time', 'N/A')
                sp_str = str(sp).strip() if sp is not None else ''
                dp_str = str(dp).strip() if dp is not None else ''
                if sp_str and dp_str:
                    systolic = parse_numeric(sp)
                    diastolic = parse_numeric(dp)
                    print(f"  Latest vital signs ({measure_time}):")
                    print(f"    Systolic BP: {systolic} mmHg")
                    print(f"    Diastolic BP: {diastolic} mmHg")
                elif sp_str:
                    systolic = parse_numeric(sp)
                    print(f"  Latest vital signs ({measure_time}):")
                    print(f"    Systolic BP: {systolic} mmHg")
                    print(f"    Diastolic BP: not available")

        # Step 2: If no BP from vitals, search text fields for direct MAP
        if systolic is not None and diastolic is not None and map_val is None:
            map_val = calculate_map(systolic, diastolic)
            map_source = f"Calculated from BP ({systolic}/{diastolic})"
            print(f"  MAP source: Calculated from systolic/diastolic BP")
        elif map_val is None:
            print("  Blood pressure not found in vital_signs. Searching clinical notes for MAP...")
            text_data = await search_text_fields(patient_id, manager)
            if text_data["map"] is not None:
                map_val = text_data["map"]
                map_source = "Direct MAP from clinical notes (arterial line)"
                print(f"  MAP found in clinical notes: {map_val} mmHg")

        if map_val is None:
            print("  ERROR: Could not determine MAP from database.")
            print("  Please provide --map argument or ensure BP is in vital_signs.")
            sys.exit(1)

        # Step 3: Get ICP
        print("\n[Step 2] Determining Intracranial Pressure (ICP)...")
        icp = icp_override

        if icp is None:
            print("  ICP not provided as argument. Searching database...")
            if 'text_data' in dir():
                icp = text_data.get("icp")
            if icp is None:
                text_data = await search_text_fields(patient_id, manager)
                icp = text_data.get("icp")

        if icp is None:
            print("  ERROR: ICP not found in database and not provided as argument.")
            print("  Usage: python main.py --patient_id <ID> --icp <ICP_VALUE>")
            sys.exit(1)

        print(f"  ICP: {icp} mmHg")

        # Step 4: Calculate MAP (if from BP) or display direct MAP
        print("\n[Step 3] Mean Arterial Pressure (MAP)...")
        if systolic is not None and diastolic is not None and map_override is None:
            print(f"  MAP = Diastolic + (Systolic - Diastolic) / 3")
            print(f"  MAP = {diastolic} + ({systolic} - {diastolic}) / 3")
            print(f"  MAP = {diastolic} + {(systolic - diastolic) / 3:.1f}")
            print(f"  MAP = {map_val:.1f} mmHg")
        else:
            print(f"  MAP = {map_val} mmHg (from {map_source or 'provided argument'})")

        # Step 5: Calculate CPP
        print("\n[Step 4] Calculating Cerebral Perfusion Pressure (CPP)...")
        cpp = calculate_cpp(map_val, icp)
        print(f"  CPP = MAP - ICP")
        print(f"  CPP = {map_val:.1f} - {icp}")
        print(f"  CPP = {cpp:.1f} mmHg")

        # Step 6: Interpretation
        print("\n[Step 5] Clinical Interpretation...")
        interpretation = interpret_cpp(cpp, age_years)
        print(f"  {interpretation}")

        # Age-specific thresholds for display
        if age_years is not None:
            thresholds = get_cpp_target_by_age(age_years)
            cpp_target = thresholds["target"]
            age_group = thresholds["age_group"]
            print(f"  Age Group: {age_group}")
            print(f"  CPP Target: >= {cpp_target} mmHg (BTF Pediatric/Adult Guidelines)")
        else:
            cpp_target = 60  # adult default
            age_group = "Adult (default - no age provided)"

        # Summary
        print("\n" + "=" * 60)
        print("SUMMARY")
        print("=" * 60)
        if age_years is not None:
            print(f"  Patient Age:      {age_years:.0f} years ({age_group})")
        if systolic is not None and diastolic is not None:
            print(f"  Blood Pressure:   {systolic}/{diastolic} mmHg")
        print(f"  MAP:              {map_val:.1f} mmHg")
        print(f"  ICP:              {icp} mmHg")
        print(f"  CPP:              {cpp:.1f} mmHg")
        print(f"  CPP Target:       >= {cpp_target} mmHg")
        print(f"  Interpretation:   {interpretation}")
        print("=" * 60)

        # Clinical guidance
        print("\nClinical Guidance:")
        if age_years is not None and age_years <= 17:
            # Pediatric-specific guidance
            if cpp >= cpp_target + 5:
                print(f"  - CPP of {cpp:.1f} mmHg meets the pediatric target of >= {cpp_target} mmHg")
                print(f"  - Continue current management; monitor for changes in ICP or MAP")
            elif cpp >= cpp_target:
                print(f"  - CPP of {cpp:.1f} mmHg is at the lower boundary of the target range (>= {cpp_target} mmHg)")
                print(f"  - Close monitoring recommended; optimize MAP and ICP to maintain CPP >= {cpp_target} mmHg")
            else:
                print(f"  - CPP of {cpp:.1f} mmHg is BELOW the pediatric target of >= {cpp_target} mmHg")
                print(f"  - This is a CRITICAL finding in a child with severe TBI")
                print(f"  - Urgent interventions to increase CPP:")
                print(f"    * Increase MAP: vasopressor support (e.g., norepinephrine), fluid resuscitation")
                print(f"    * Decrease ICP: hyperosmolar therapy (mannitol/hypertonic saline),")
                print(f"      sedation/analgesia, head elevation 30 deg, CSF drainage if EVD in place")
                if cpp < thresholds["severely_critical"]:
                    print(f"  - EXTREME RISK: CPP < {thresholds['severely_critical']} mmHg risks irreversible cerebral ischemia")
                    print(f"  - Consider emergent decompressive craniectomy if refractory")
        else:
            # Adult guidance
            if cpp >= 70:
                print(f"  - CPP of {cpp:.1f} mmHg indicates adequate cerebral perfusion")
                print(f"  - Continue current management; monitor for changes in ICP or MAP")
            if cpp >= 60 and cpp < 70:
                print(f"  - CPP of {cpp:.1f} mmHg is at the lower end of the target range")
                print(f"  - Close monitoring recommended; optimize MAP and ICP to maintain CPP >= 60-70 mmHg")
                print(f"  - Consider vasopressor titration to increase MAP if needed")
            if cpp < 60:
                print(f"  - CPP of {cpp:.1f} mmHg is BELOW the recommended threshold of 60 mmHg")
                print(f"  - Consider interventions to increase CPP:")
                print(f"    * Increase MAP: vasopressor support (e.g., norepinephrine)")
                print(f"    * Decrease ICP: osmolar therapy (mannitol/hypertonic saline),")
                print(f"      sedation, CSF drainage, decompressive measures")
            if cpp < 50:
                print(f"  - CRITICAL: CPP < 50 mmHg is associated with cerebral ischemia")
                print(f"  - Urgent and aggressive intervention is warranted")
        print()

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Cerebral Perfusion Pressure (CPP = MAP - ICP)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    parser.add_argument(
        "--icp",
        type=float,
        default=None,
        help="Intracranial pressure in mmHg (from ICP monitor)"
    )
    parser.add_argument(
        "--map",
        type=float,
        default=None,
        dest="map_val",
        help="Mean arterial pressure in mmHg (from arterial line, overrides BP calculation)"
    )
    parser.add_argument(
        "--age",
        type=float,
        default=None,
        dest="age_years",
        help="Patient age in years (enables pediatric-specific CPP targets per BTF guidelines)"
    )

    args = parser.parse_args()
    asyncio.run(main(args.patient_id, args.icp, args.map_val, args.age_years))
